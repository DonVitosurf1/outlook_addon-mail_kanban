"""Outlook and local model commands for the WebView2 desktop board."""
from __future__ import annotations

import json
import logging
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from dataclasses import asdict, replace
from datetime import datetime, timedelta
from threading import Event, Lock
from urllib.parse import urldefrag, urlsplit

from .config import Config
from .models import SENT_KEY, MailCard
from .outlook_service import OL_FOLDER_SENT, MailServiceError, OutlookService, _list_separator

log = logging.getLogger(__name__)


@contextmanager
def _com_apartment():
    try:
        import pythoncom
    except ImportError as exc:
        raise MailServiceError("pywin32 fehlt. Bitte Mail-Board.cmd einrichten ausführen und das Board neu starten.") from exc
    pythoncom.CoInitializeEx(pythoncom.COINIT_APARTMENTTHREADED)
    try:
        yield
    finally:
        pythoncom.CoUninitialize()


def _identity(store_id: str, entry_id: str) -> str:
    # Outlook IDs are hex. The separator also keeps this ID usable as a DOM id.
    return f"{store_id}-{entry_id}"


def _date(value: datetime | None) -> str:
    return value.isoformat(timespec="seconds") if value else ""


def _card(mail: MailCard, folder: dict | None) -> dict:
    return {
        "id": _identity(mail.store_id, mail.entry_id), "storeId": mail.store_id,
        "folderId": folder["id"] if folder else "", "folder": mail.folder_path,
        "subject": mail.subject, "sender": mail.sender, "senderEmail": mail.sender_email,
        "body": mail.long_preview or mail.preview, "tags": mail.keywords,
        "attachments": mail.attachments, "received": _date(mail.received),
        "status": mail.status.value, "hasStatus": mail.has_status, "statusSince": _date(mail.since),
        "isSent": mail.is_sent, "recipients": mail.recipients, "recipientEmails": mail.recipient_emails,
        "conversationId": mail.conversation_id, "followUp": _date(mail.follow_up),
        "snoozeUntil": _date(mail.snooze_until), "note": mail.note,
    }


class OutlookReader:
    commands = frozenset({
        "outlook_folders", "outlook_board", "outlook_folder", "outlook_folder_page",
        "outlook_categories", "outlook_correspondence",
    })
    _writes = frozenset({
        "outlook_move", "outlook_undo", "outlook_status", "outlook_field", "outlook_tags",
        "outlook_draft", "outlook_compose", "outlook_sync_colors", "project_create", "project_rename", "project_move",
    })
    _moves = frozenset({"outlook_move", "outlook_undo", "project_move"})

    def __init__(self, config: Config, service_factory=OutlookService, apartment=_com_apartment, *,
                 writable: bool = False, cache_path=None):
        self._config = config
        self._service_factory = service_factory
        self._apartment = apartment
        self._writable = writable
        self._cache_path = cache_path
        self._worker = ThreadPoolExecutor(max_workers=1, thread_name_prefix="Outlook-Web-COM")
        self._ai_worker = ThreadPoolExecutor(max_workers=2, thread_name_prefix="Outlook-Web-KI") if writable else None
        self._folders: dict[str, dict] = {}
        self._by_key: dict[tuple[str, str], dict] = {}
        self._batch_lock = Lock()
        self._batch_active = self._allow_move = self._closing = False
        self._batch_finished = Event()
        self._batch_finished.set()

    def __enter__(self):
        return self

    def __exit__(self, *_exc):
        if self._ai_worker is not None:
            self._ai_worker.shutdown(wait=False, cancel_futures=True)
        self._worker.shutdown(cancel_futures=True)

    def read(self, command: str, args: dict):
        if command in self.commands:
            return self._worker.submit(self._read, command, args).result()
        if not self._writable:
            raise ValueError("Dieser Outlook-Befehl ist im Lesemodus nicht verfügbar.")
        if command.startswith("ai_"):
            return self._ai_worker.submit(self._local_ai, command, args).result()
        if command not in {"web_config", "outlook_prefix", "outlook_batch", "outlook_test_window"}:
            self._outlook_handler(command)
        return self._worker.submit(self._read, command, args).result()

    def may_close(self) -> bool:
        with self._batch_lock:
            self._closing = True
            return not self._batch_active

    def wait_for_batch(self) -> None:
        self._batch_finished.wait()

    def _batch(self, args: dict) -> None:
        active = args.get("active")
        if type(active) is not bool or type(args.get("allowMove", False)) is not bool:
            raise ValueError("Ungültige Outlook-Schreibfreigabe.")
        with self._batch_lock:
            if active and self._closing:
                raise ValueError("Das Outlook-Board wird geschlossen.")
            if active and self._batch_active:
                raise ValueError("Ein Outlook-Schreibvorgang läuft bereits.")
            self._batch_active = active
            self._allow_move = active and args.get("allowMove", False)
            if active:
                self._batch_finished.clear()
            else:
                self._batch_finished.set()

    def reset_batch(self) -> None:
        self._worker.submit(self._batch, {"active": False})

    def _settings(self) -> dict:
        settings = asdict(self._config)
        for key in ("path", "knowledge_dir", "allow_move", "reply_to_offen"):
            del settings[key]
        for key in ("llm_url", "embedding_url"):
            try:
                url = urlsplit(settings[key])
                if (url.scheme not in ("http", "https") or url.hostname not in ("127.0.0.1", "localhost", "::1")
                        or url.username or url.password or url.query or url.fragment):
                    del settings[key]
            except ValueError:
                del settings[key]
        return settings

    def _local_ai(self, command: str, args: dict):
        from . import web_ai_chat, web_ai_embeddings

        if command in web_ai_chat.COMMANDS:
            return web_ai_chat.execute(command, args)
        if command in web_ai_embeddings.COMMANDS:
            return web_ai_embeddings.execute(command, args, cache_path=self._cache_path)
        raise ValueError("Unbekannter Befehl für lokale KI.")

    @staticmethod
    def _outlook_handler(command: str):
        from . import web_folder_ops, web_mail_actions, web_mail_writes

        for module in (web_mail_writes, web_folder_ops, web_mail_actions):
            if command in module.COMMANDS:
                return module
        raise ValueError("Unbekannter Outlook-Befehl.")

    def _folder(self, folder_id: str) -> dict:
        folder = self._folders.get(folder_id) if isinstance(folder_id, str) else None
        if folder is None:
            raise ValueError("Dieser Ordner ist unbekannt. Bitte Outlook erneut verbinden.")
        return folder

    def _request_config(self, command: str, args: dict) -> Config:
        config = self._config
        if not self._writable:
            return config
        overrides = {}
        if command in ("outlook_board", "outlook_folder"):
            for name, key, low, high in (
                ("inboxDays", "inbox_days", 0, 36500),
                ("doneDays", "done_days", 0, 36500),
                ("limit", "max_items_per_folder", 0, 5000),
            ):
                if name in args:
                    value = args[name]
                    if type(value) is not int or not low <= value <= high:
                        raise ValueError("Ungültiger Zeitraum oder ungültige Anzahl für Outlook.")
                    overrides[key] = value
        if command in ("outlook_board", "outlook_correspondence") and "folders" in args:
            ids = args["folders"]
            if not isinstance(ids, list) or len(ids) > len(self._folders):
                raise ValueError("Ungültige Outlook-Ordnerauswahl.")
            overrides["project_folders"] = [self._folder(folder_id)["key"] for folder_id in ids]
            if command == "outlook_correspondence":
                overrides.update(suggestion_folders=[], archive_folder="")
        if command == "outlook_board" and "archive" in args:
            overrides["archive_folder"] = self._folder(args["archive"])["key"] if args["archive"] else ""
        return replace(config, **overrides) if overrides else config

    def _read(self, command: str, args: dict):
        if command == "web_config":
            return self._settings()
        if command == "outlook_prefix":
            prefix = args.get("prefix")
            if (not isinstance(prefix, str) or not prefix.strip() or len(prefix) > 128
                    or _list_separator() in prefix
                    or any(ord(char) < 32 or 127 <= ord(char) < 160 for char in prefix)):
                raise ValueError("Ungültiges Statuspräfix.")
            self._config = replace(self._config, status_prefix=prefix)
            return None
        if command == "outlook_batch":
            return self._batch(args)
        if command in self._writes and not self._batch_active:
            raise ValueError("Bitte die Outlook-Änderung zuerst im Board bestätigen.")
        if command in self._moves and not self._allow_move:
            raise ValueError("Outlook-Verschiebungen wurden für diese Aktion nicht freigegeben.")
        folder = self._folder(args.get("folder")) if command == "outlook_folder" else None
        config = self._request_config(command, args)
        failure = None
        with self._apartment():
            service = self._service_factory(config)
            try:
                return self._execute(service, command, args, folder, config)
            except (MailServiceError, ValueError) as exc:
                failure = str(exc)
            except Exception:
                log.exception("Fehler beim Lesen aus Outlook")
                failure = "Die Daten konnten nicht aus Outlook gelesen werden."
            finally:
                # COM proxies must be released before CoUninitialize on this thread.
                del service
        raise MailServiceError(failure)

    def _execute(self, service, command: str, args: dict, folder: dict | None, config: Config):
        if command == "outlook_folders":
            self._folders = {}
            self._by_key = {}
            rows = self._folder_rows(service.folder_tree(include_ids=True))
            self._folders = {row["id"]: row for row in rows}
            self._index_folders()
            return [{
                "id": row["id"], "name": row["name"], "isInbox": row["isInbox"],
                "path": row["key"] if self._writable else row["path"],
                **({"parentId": row["parentId"], "rootId": row["rootId"], "omitted": row["omitted"]}
                   if self._writable else {}),
                **({"isDeleted": True} if self._writable and row["is_deleted"] else {}),
            } for row in rows]
        if command == "outlook_categories":
            return [{"name": name, "color": color} for name, color in service.category_colors().items()]
        if command == "outlook_folder_page":
            from .web_mail_actions import folder_page
            return service._call(folder_page, service, args.get("folder"), self._folders,
                                 args.get("limit"), args.get("cursor"))
        if command == "outlook_correspondence":
            if self._writable:
                from . import web_mail_actions

                return web_mail_actions.execute(service, command, args, self._folders)
            return self._correspondence(service, args)
        if command == "outlook_test_window":
            service.connect()
            return {"connected": True}
        if command not in self.commands:
            module = self._outlook_handler(command)
            options = {"allow_move": self._allow_move} if command in {
                "outlook_move", "outlook_undo", "outlook_status", "outlook_field", "outlook_tags",
            } else {}
            result = module.execute(service, command, args, self._folders, **options)
            if command.startswith("project_"):
                self._index_folders()
            return result
        if self._writable:
            return service._call(self._live_rows, service, args, folder, config)
        if folder is not None:
            cards = service.folder_mails_by_id(
                folder["entry_id"], folder["store_id"], SENT_KEY if folder["is_sent"] else folder["key"],
                config.max_items_per_folder,
            )
            return [_card(mail, folder) for mail in cards]
        return [_card(mail, self._by_key.get((mail.store_id, mail.folder_key.casefold()))) for mail in service.fetch_cards()]

    def _live_rows(self, service, args: dict, folder: dict | None, config: Config) -> list[dict]:
        from .web_mail_actions import board_rows, folder_rows
        from .web_mail_writes import verified_folder

        limits = {
            "inbox_days": config.inbox_days,
            "done_days": config.done_days,
            "limit": config.max_items_per_folder,
        }
        if folder is not None:
            selected = verified_folder(service, folder["id"], self._folders)
            return folder_rows(service, selected, **limits)

        inbox = service._inbox()
        sent = service._ns.GetDefaultFolder(OL_FOLDER_SENT)
        if "folders" in args:
            targets = list(args["folders"])
            if args.get("archive"):
                targets.append(args["archive"])
        else:
            keys = [*config.project_folders, config.archive_folder]
            targets = [
                row["id"] for key in keys
                if key and (row := self._by_key.get((inbox.StoreID, key.casefold()))) is not None
            ]
        selected = [inbox, sent, *(verified_folder(service, target, self._folders)
                                   for target in dict.fromkeys(targets))]
        result = {}
        inbox_id = _identity(inbox.StoreID, inbox.EntryID).casefold()
        seen_folders = set()
        for current in selected:
            identity = _identity(current.StoreID, current.EntryID).casefold()
            if identity in seen_folders:
                continue
            seen_folders.add(identity)
            for row in board_rows(service, current, is_inbox=identity == inbox_id, **limits):
                result.setdefault(row["id"].casefold(), row)
        return list(result.values())

    def _index_folders(self) -> None:
        rows = self._folders.values()
        self._by_key = {(row["store_id"], row["key"].casefold()): row for row in rows}
        self._by_key.update({(row["store_id"], SENT_KEY): row for row in rows if row.get("is_sent")})

    @staticmethod
    def _folder_rows(nodes: list[dict], prefix: str = "") -> list[dict]:
        rows = []
        for node in nodes:
            path = f"{prefix}/{node['name']}" if prefix else node["name"]
            rows.append({
                "id": _identity(node["store_id"], node["entry_id"]), "key": node["key"],
                "name": node["name"], "path": path, "isInbox": node["is_inbox"],
                "entry_id": node["entry_id"], "store_id": node["store_id"], "is_sent": node.get("is_sent", False),
                "is_deleted": node.get("is_deleted", False),
                "parentId": _identity(node["store_id"], node["parent_entry_id"]) if node.get("parent_entry_id") else "",
                "rootId": _identity(node["store_id"], node["root_entry_id"]) if node.get("root_entry_id") else "",
                "omitted": node.get("omitted", 0),
            })
            rows.extend(OutlookReader._folder_rows(node["children"], path))
        return rows

    def _correspondence(self, service, args: dict) -> dict:
        days = args.get("days", self._config.sent_days)
        if type(days) is not int or not 1 <= days <= 36500:
            raise ValueError("Ungültiger Zeitraum für gesendete Mails.")
        incoming = service.incoming_since(datetime.now() - timedelta(days=days))
        sent = service.sent_mails(days)
        return {
            "incoming": [{
                "id": _identity(mail.store_id, mail.entry_id), "subject": mail.subject,
                "folderId": self._by_key.get((mail.store_id, mail.folder_key.casefold()), {}).get("id", ""),
                "sender": mail.sender, "senderEmail": mail.sender_email,
                "received": _date(mail.received), "conversationId": mail.conversation_id,
            } for mail in incoming],
            "sent": [{
                "id": _identity(mail.store_id, mail.entry_id), "subject": mail.subject,
                "folderId": self._by_key.get((mail.store_id, SENT_KEY), {}).get("id", ""),
                "sender": "", "recipients": mail.recipients,
                "received": _date(mail.sent), "conversationId": mail.conversation_id, "isSent": True,
            } for mail in sent],
        }


class OutlookReadBridge:
    def __init__(self, reader: OutlookReader):
        self._reader = reader
        self._window = None

    def _bind_window(self, window) -> None:
        self._window = window

    def invoke(self, command: str, args: dict) -> dict:
        window = self._window
        try:
            current = window.get_current_url() if window is not None else None
        except Exception:
            current = None
        if not current or urldefrag(str(current)).url != window.real_url:
            return {"error": "Outlook-Daten sind nur im lokalen Board verfügbar."}
        if not isinstance(command, str) or not isinstance(args, dict):
            return {"error": "Ungültiger Outlook-Aufruf."}
        try:
            result = self._reader.read(command, args)
            return {"value": result if command.startswith("ai_") or command == "web_config"
                    else json.dumps(result, ensure_ascii=False)}
        except (MailServiceError, ValueError) as exc:
            return {"error": str(exc)}
        except Exception:
            log.exception("Fehler beim Lesen aus Outlook")
            return {"error": "Die Daten konnten nicht aus Outlook gelesen werden."}
