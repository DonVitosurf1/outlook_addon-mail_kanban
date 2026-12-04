"""Zugriff auf das klassische Outlook über das COM-Objektmodell (pywin32).

Alle Methoden dieser Klasse dürfen nur aus dem Thread aufgerufen werden, in dem
`connect()` lief (der Worker-Thread, siehe worker.py). Dort wurde vorher
`pythoncom.CoInitialize()` ausgeführt.
"""
from __future__ import annotations

import ctypes
import logging
from html import escape
import re
import subprocess
import sys
import time
from datetime import datetime, timedelta

from .config import Config
from .models import (
    INBOX_KEY,
    SENT_KEY,
    SentMail,
    FolderOption,
    IncomingMail,
    MailCard,
    Status,
    join_categories,
    keywords_from_categories,
    parse_categories,
    replace_keywords,
    replace_status,
    apply_keyword_change,
    status_category,
    status_from_categories,
)

log = logging.getLogger(__name__)

OL_FOLDER_INBOX = 6
OL_FOLDER_SENT = 5
OL_FOLDER_DELETED = 3
OL_MAIL_CLASS = 43
OL_CATEGORY_COLOR_NONE = 0
OL_MAIL_ITEM_TYPE = 0   # Folder.DefaultItemType für Mail-Ordner
OL_DATETIME = 5         # OlUserPropertyType.olDateTime

# Eigenes Feld an der Mail: seit wann der aktuelle Status gilt
STATUS_SINCE_PROP = "KanbanStatusSeit"
# Eigene Nachfass-Frist („Warten“) und Wiedervorlage – ebenfalls unsichtbare Felder an der Mail
FOLLOW_UP_PROP = "KanbanNachfassen"
SNOOZE_PROP = "KanbanWiedervorlage"
NOTE_PROP = "KanbanNotiz"   # eigene Notiz zur Karte
VORGANG_PROP = "KanbanVorgang"  # Vorgangs-ID
OL_TEXT = 1                 # OlUserPropertyType.olText
MAX_NOTE_CHARS = 500
OL_FORMAT_PLAIN, OL_FORMAT_HTML = 1, 2
# Länge der Vorschau beim Darüberfahren
LONG_PREVIEW_CHARS = 700
# Obergrenze für Mails mit Status je Ordner (Schutz, falls der Filter versagt)
MAX_STATUS_ITEMS = 5000
ENCRYPTED_PREVIEW = "Verschlüsselte Mail – den Text bitte in Outlook lesen."
# Antwortsuche: höchstens so viele der neuesten Mails je Ordner prüfen
REPLY_SCAN_PER_FOLDER = 400
MAX_RECIPIENTS = 20

# HRESULTs, die bedeuten "Outlook ist weg / nicht erreichbar"
_HR_DISCONNECTED = {
    -2147023174,  # RPC-Server nicht verfügbar
    -2147023170,  # Remoteprozeduraufruf fehlgeschlagen
    -2147417848,  # Objekt vom Client getrennt
    -2147221021,  # Vorgang nicht verfügbar (GetActiveObject)
}
# HRESULTs, die bedeuten "Outlook ist gerade beschäftigt" (z. B. ein offener Dialog in Outlook)
_HR_BUSY = {
    -2147418111,  # RPC_E_CALL_REJECTED
    -2147417846,  # RPC_E_SERVERCALL_RETRYLATER
}
BUSY_RETRIES = 3       # so oft kurz warten und erneut versuchen
BUSY_WAIT = 0.5        # Sekunden


class MailServiceError(Exception):
    """Basisklasse für Fehler, die der Benutzer sehen soll."""


class OutlookUnavailable(MailServiceError):
    pass


class OutlookBusy(MailServiceError):
    """Outlook läuft, nimmt aber gerade keine Aufträge an (meist ein offenes Dialogfenster)."""


class OutlookClosed(OutlookUnavailable):
    """Outlook läuft nicht (z. B. vom Benutzer geschlossen). Die App startet es
    absichtlich nicht selbst – sonst liefe ein unsichtbares Outlook im Hintergrund."""


class MailNotFound(MailServiceError):
    pass


class MoveNotAllowed(MailServiceError):
    pass


class FolderNotFound(MailServiceError):
    pass


def _list_separator() -> str:
    """Listentrennzeichen der Windows-Ländereinstellung (DE meist ';')."""
    try:
        buf = ctypes.create_unicode_buffer(8)
        # LOCALE_USER_DEFAULT = 0x0400, LOCALE_SLIST = 0x0C
        if ctypes.windll.kernel32.GetLocaleInfoW(0x0400, 0x0C, buf, len(buf)):
            return buf.value or ";"
    except Exception:  # noqa: BLE001 – nur Windows; sonst Fallback
        pass
    return ";"


def _naive(dt) -> datetime | None:
    """pywin32 liefert Zeiten als lokale Zeit mit (falscher) UTC-Zeitzone.
    Wir arbeiten intern mit naiven lokalen Zeiten."""
    if dt is None:
        return None
    return datetime(dt.year, dt.month, dt.day, dt.hour, dt.minute, dt.second)


def outlook_process_running() -> bool:
    """Läuft OUTLOOK.EXE für diesen Benutzer? (ohne Konsolenfenster abgefragt)"""
    if sys.platform != "win32":
        return False
    try:
        out = subprocess.run(
            ["tasklist", "/FI", "IMAGENAME eq OUTLOOK.EXE", "/NH"],
            capture_output=True, text=True, timeout=5,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        ).stdout
    except Exception:  # noqa: BLE001
        return False
    return "outlook.exe" in out.lower()


def start_outlook() -> None:
    """Startet das klassische Outlook sichtbar (wie ein Doppelklick)."""
    if sys.platform == "win32":
        subprocess.Popen(  # noqa: S603, S607
            ["cmd", "/c", "start", "", "outlook.exe"],
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )


def _hresult(exc: Exception) -> int | None:
    args = getattr(exc, "args", ())
    return args[0] if args and isinstance(args[0], int) else None


def friendly_com_error(exc: Exception) -> str:
    """Klartext für einen COM-Fehler: Outlooks eigene Beschreibung, falls vorhanden,
    sonst ein allgemeiner Satz – nie der rohe Fehlercode (der steht im Protokoll)."""
    args = getattr(exc, "args", ())
    info = args[2] if len(args) > 2 else None
    if isinstance(info, tuple) and len(info) > 2 and info[2]:
        return f"Outlook meldet: {str(info[2]).strip()}"
    return "Outlook hat die Aktion abgelehnt. Einzelheiten stehen im Protokoll (Einstellungen → Erweitert → Ordner öffnen)."



def _insert_text_above_quote(draft, text: str) -> None:
    """Text über das Zitat eines Antwortentwurfs setzen (Nachfassen, KI-Antwort).
    HTML: ein Absatz je Zeile, maskiert. RTF: nichts einfügen (würde die Formatierung zerstören)."""
    try:
        if draft.BodyFormat == OL_FORMAT_HTML:
            html = draft.HTMLBody or ""
            paragraphs = "".join(f"<p class=MsoNormal>{escape(line) or '&nbsp;'}</p>"
                                 for line in text.split("\n"))
            m = re.search(r"<body[^>]*>", html, re.IGNORECASE)
            if m:
                draft.HTMLBody = html[:m.end()] + paragraphs + html[m.end():]
        elif draft.BodyFormat == OL_FORMAT_PLAIN:
            draft.Body = f"{text}\n\n{draft.Body or ''}"
    except Exception as exc:  # noqa: BLE001
        log.warning("Text nicht in den Entwurf eingefügt: %s", exc)

class OutlookService:
    def __init__(self, config: Config):
        self.config = config
        self._app = None
        self._ns = None
        self._sep = ";"
        self._inbox_name = "Posteingang"
        self._me = ""   # eigene Adresse (wie sie in SenderEmailAddress steht)
        self._my_addresses: set[str] = set()   # alle eigenen Adressen: Exchange-intern und SMTP
        # Exchange-interne Adresse („/O=EXCHANGE…“) -> SMTP-Adresse (einmal je Absender nachschlagen)
        self._smtp_cache: dict[str, str] = {}
        # Vorschau-Cache: (EntryID, Änderungszeit) -> Text. Der Body ist das
        # Teuerste beim Lesen; beim Aktualisieren alle 30 s spart das viel Zeit.
        self._preview_cache: dict[tuple, str] = {}

    # ------------------------------------------------------------------ Verbindung
    def connect(self) -> None:
        """Dockt an ein laufendes Outlook an. Startet Outlook NICHT selbst."""
        try:
            import win32com.client  # noqa: PLC0415 – nur unter Windows vorhanden
        except ImportError as exc:
            raise OutlookUnavailable(
                "pywin32 ist nicht installiert (pip install pywin32) oder dies ist kein Windows."
            ) from exc
        self._app = self._ns = None
        try:
            app = win32com.client.GetActiveObject("Outlook.Application")
        except Exception:  # noqa: BLE001
            # Outlook kann laufen, ohne schon angemeldet zu sein (kurz nach dem Start).
            # Dann verbindet Dispatch mit DIESEM Prozess – ein neues Outlook entsteht nicht.
            if not outlook_process_running():
                raise OutlookClosed(
                    "Outlook ist nicht geöffnet. Bitte das klassische Outlook starten – "
                    "das Board verbindet sich dann von selbst."
                ) from None
            try:
                app = win32com.client.Dispatch("Outlook.Application")
            except Exception as exc:  # noqa: BLE001
                raise OutlookUnavailable(
                    f"Outlook läuft, aber die Verbindung klappt nicht ({exc}). Läuft Outlook "
                    "vielleicht „als Administrator“ und das Board nicht (oder umgekehrt)?"
                ) from exc
        try:
            ns = app.GetNamespace("MAPI")
            self._inbox_name = ns.GetDefaultFolder(OL_FOLDER_INBOX).Name
        except Exception as exc:  # noqa: BLE001
            raise OutlookUnavailable(
                f"Outlook antwortet nicht – vielleicht startet es gerade noch? ({exc})"
            ) from exc
        self._app, self._ns = app, ns
        self._me, self._my_addresses = self._own_addresses(ns)
        self._sep = _list_separator()
        log.info("Mit Outlook verbunden, Kategorien-Trennzeichen %r", self._sep)

    @staticmethod
    def _own_addresses(ns) -> tuple[str, set[str]]:
        """Eigene Adressen. Bei Exchange liefert Outlook oft nur die interne Form
        („/O=EXCHANGELABS/…/CN=…“) – dazu kommen die SMTP-Adresse und die Adressen aller Konten,
        damit „selbst gesendet“ in beiden Schreibweisen erkannt wird."""
        addresses: set[str] = set()
        me = ""
        try:
            entry = ns.CurrentUser.AddressEntry
            me = (entry.Address or "").strip().lower()
            addresses.add(me)
            try:
                user = entry.GetExchangeUser()
                if user is not None and user.PrimarySmtpAddress:
                    addresses.add(user.PrimarySmtpAddress.strip().lower())
            except Exception:  # noqa: BLE001 – kein Exchange-Konto
                pass
        except Exception:  # noqa: BLE001
            pass
        try:
            for account in ns.Accounts:
                smtp = (getattr(account, "SmtpAddress", "") or "").strip().lower()
                if smtp:
                    addresses.add(smtp)
        except Exception:  # noqa: BLE001
            pass
        addresses.discard("")
        return me, addresses

    def _smtp(self, address: str, entry_getter) -> str:
        """SMTP-Adresse statt der Exchange-internen Form. entry_getter liefert den AddressEntry
        (nur bei Bedarf aufgerufen, Ergebnis zwischengespeichert)."""
        address = (address or "").strip()
        if not address.startswith("/"):
            return address
        key = address.lower()
        cached = self._smtp_cache.get(key)
        if cached is None:
            cached = address
            try:
                user = entry_getter().GetExchangeUser()
                if user is not None and user.PrimarySmtpAddress:
                    cached = user.PrimarySmtpAddress.strip()
            except Exception as exc:  # noqa: BLE001 – Verteiler, Kontakt ohne Exchange-Konto …
                log.debug("SMTP-Adresse nicht ermittelt: %s", exc)
            if len(self._smtp_cache) > 2000:
                self._smtp_cache.clear()
            self._smtp_cache[key] = cached
        return cached

    def _sender_address(self, item) -> str:
        """Absender als SMTP-Adresse (bei Exchange-Absendern nachgeschlagen)."""
        return self._smtp(self._get(item, "SenderEmailAddress"), lambda: item.Sender)

    def _recipient_addresses(self, item) -> list[str]:
        """Adressen der Empfänger (für die Antwort-Erkennung bei gesendeten Warten-Mails)."""
        result = []
        try:
            recipients = item.Recipients
            for i in range(1, min(recipients.Count, MAX_RECIPIENTS) + 1):
                rec = recipients.Item(i)
                address = self._smtp(str(rec.Address or ""), lambda r=rec: r.AddressEntry)
                if address:
                    result.append(address)
        except Exception as exc:  # noqa: BLE001
            log.debug("Empfänger nicht gelesen: %s", exc)
        return result

    def _call(self, func, *args):
        """Führt einen COM-Zugriff aus; bei verlorener Verbindung einmal neu verbinden.

        Ist Outlook inzwischen geschlossen, kommt OutlookClosed – die App wartet
        dann, bis Outlook wieder läuft, statt es selbst zu starten. Ist Outlook nur
        beschäftigt, wird kurz gewartet. COM-Fehler werden als verständlicher Text
        gemeldet (MailServiceError); Programmierfehler bleiben unverändert sichtbar."""
        if self._ns is None:
            self.connect()
        try:
            return self._attempt(func, *args)
        except MailServiceError:
            raise
        except Exception as exc:  # noqa: BLE001
            if _hresult(exc) in _HR_DISCONNECTED or not self._alive():
                log.warning("Outlook-Verbindung verloren (%s), verbinde neu …", exc)
                self._app = self._ns = None
                self.connect()   # wirft OutlookClosed, wenn Outlook weg ist
                try:
                    return self._attempt(func, *args)
                except MailServiceError:
                    raise
                except Exception as exc2:  # noqa: BLE001
                    self._raise_friendly(exc2)
            self._raise_friendly(exc)

    @staticmethod
    def _attempt(func, *args):
        """Ruft func auf; lehnt Outlook ab, weil es beschäftigt ist, kurz warten und erneut."""
        for attempt in range(BUSY_RETRIES + 1):
            try:
                return func(*args)
            except Exception as exc:  # noqa: BLE001
                if _hresult(exc) not in _HR_BUSY:
                    raise
                if attempt < BUSY_RETRIES:
                    time.sleep(BUSY_WAIT)
                    continue
                log.warning("Outlook beschäftigt, Aufruf abgelehnt: %r", exc)
                raise OutlookBusy(
                    "Outlook ist gerade beschäftigt – vermutlich ist dort ein Dialogfenster offen. "
                    "Bitte das Fenster in Outlook schließen und die Aktion wiederholen."
                ) from exc
        return None  # nicht erreichbar

    @staticmethod
    def _raise_friendly(exc: Exception):
        if _hresult(exc) is None:
            raise exc   # kein COM-Fehler: unverändert weiterreichen (landet mit Details im Protokoll)
        log.warning("Outlook-Fehler: %r", exc)
        raise MailServiceError(friendly_com_error(exc)) from exc

    def _alive(self) -> bool:
        try:
            self._ns.GetDefaultFolder(OL_FOLDER_INBOX).Name  # noqa: B018
            return True
        except Exception:  # noqa: BLE001
            return False

    # ------------------------------------------------------------------ Kategorien
    def ensure_categories(self) -> list[str]:
        """Legt fehlende Statuskategorien in der Outlook-Hauptkategorienliste an.
        Gibt die Namen der neu angelegten Kategorien zurück."""
        return self._call(self._ensure_categories)

    def _ensure_categories(self) -> list[str]:
        existing = {c.Name.casefold() for c in self._ns.Categories}
        created = []
        for status in Status.ordered():
            name = status_category(status, self.config.status_prefix)
            if name.casefold() in existing:
                continue
            try:
                self._ns.Categories.Add(name, self.config.outlook_color(status))
                created.append(name)
            except Exception as exc:  # noqa: BLE001
                # Mails können die Kategorie trotzdem tragen; sie ist dann nur farblos.
                log.warning("Kategorie %s konnte nicht angelegt werden: %s", name, exc)
        return created

    def sync_category_colors(self) -> None:
        """Setzt die Farben der Statuskategorien in Outlook auf die konfigurierten."""
        self._call(self._sync_category_colors)

    def _sync_category_colors(self) -> None:
        self._ensure_categories()
        wanted = {
            status_category(s, self.config.status_prefix).casefold(): self.config.outlook_color(s)
            for s in Status
        }
        for cat in self._ns.Categories:
            color = wanted.get(cat.Name.casefold())
            if color is not None and cat.Color != color:
                try:
                    cat.Color = color
                except Exception as exc:  # noqa: BLE001
                    log.warning("Farbe von %s nicht geändert: %s", cat.Name, exc)

    def category_colors(self) -> dict[str, int]:
        """Farbe (OlCategoryColor) jeder Kategorie der Outlook-Hauptliste – damit Schlagwörter auf
        dem Board so aussehen wie in Outlook."""
        return self._call(lambda: {c.Name: int(c.Color or 0) for c in self._ns.Categories})

    def list_keywords(self) -> list[str]:
        """Alle Kategorien der Outlook-Hauptliste außer den Statuskategorien."""
        return self._call(self._list_keywords)

    def _list_keywords(self) -> list[str]:
        names = [c.Name for c in self._ns.Categories]
        return sorted(keywords_from_categories(names, self.config.status_prefix), key=str.casefold)

    def _ensure_master_category(self, name: str) -> None:
        if any(c.Name.casefold() == name.casefold() for c in self._ns.Categories):
            return
        try:
            self._ns.Categories.Add(name, OL_CATEGORY_COLOR_NONE)
        except Exception as exc:  # noqa: BLE001
            log.warning("Kategorie %s konnte nicht angelegt werden: %s", name, exc)

    # ------------------------------------------------------------------ Ordner
    def folder_options(self) -> list[FolderOption]:
        """Posteingang plus alle vorhandenen Board- und Ablageordner."""
        return self._call(self._folder_options)

    def _folder_options(self) -> list[FolderOption]:
        options = [FolderOption(INBOX_KEY, self._inbox_name)]
        for key in self.config.move_folders:
            if self._find_folder(key) is not None:
                options.append(FolderOption(key, self._label(key)))
        return options

    def missing_folders(self) -> list[str]:
        return self._call(lambda: [k for k in self.config.move_folders if self._find_folder(k) is None])

    def _inbox(self):
        return self._ns.GetDefaultFolder(OL_FOLDER_INBOX)

    def _find_folder(self, key: str):
        """Sucht einen Ordner. 'A/B' = relativ zum Posteingang, '/A/B' = ab der
        Postfach-Wurzel. Groß-/Kleinschreibung egal. None, wenn es ihn nicht gibt."""
        if key == SENT_KEY:
            return self._ns.GetDefaultFolder(OL_FOLDER_SENT)
        inbox = self._inbox()
        if key == INBOX_KEY:
            return inbox
        folder = inbox.Parent if key.startswith("/") else inbox
        for part in key.strip("/").split("/"):
            part = part.strip()
            match = None
            for sub in folder.Folders:
                if sub.Name.casefold() == part.casefold():
                    match = sub
                    break
            if match is None:
                return None
            folder = match
        return folder

    @staticmethod
    def _label_for(key: str, inbox_name: str) -> str:
        if key == SENT_KEY:
            return "Gesendet"
        return inbox_name if key == INBOX_KEY else key.lstrip("/")

    def _label(self, key: str) -> str:
        return self._label_for(key, self._inbox_name)

    def folder_tree(self, *, include_ids: bool = False) -> list[dict]:
        """Ordnerbaum des Standardpostfachs für den Auswahldialog.

        Jeder Knoten: {"name", "key", "children", "is_inbox"}. Ordner unter dem
        Posteingang bekommen relative Schlüssel, alle anderen absolute ("/…").
        Nur Mail-Ordner (keine Kalender, Kontakte usw.)."""
        return self._call(self._folder_tree, include_ids)

    def _folder_tree(self, include_ids: bool = False) -> list[dict]:
        inbox = self._inbox()
        inbox_id = inbox.EntryID
        root = inbox.Parent
        sent_id = self._ns.GetDefaultFolder(OL_FOLDER_SENT).EntryID if include_ids else None
        root_id = root.EntryID if include_ids else None
        store_id = inbox.StoreID if include_ids else None
        deleted_id = None
        if include_ids:
            try:
                deleted = self._ns.GetDefaultFolder(OL_FOLDER_DELETED)
                if deleted.StoreID.casefold() == store_id.casefold():
                    deleted_id = deleted.EntryID.casefold()
            except Exception as exc:
                log.debug("Outlook-Papierkorb nicht verfügbar: %s", exc)

        def hidden_mail_folders(folder) -> int:
            count = 0
            pending = [folder]
            visited = {folder.EntryID.casefold()}
            while pending:
                parent = pending.pop()
                try:
                    for sub in parent.Folders:
                        if (sub.DefaultItemType != OL_MAIL_ITEM_TYPE
                                or sub.StoreID.casefold() != store_id.casefold()):
                            continue
                        identity = sub.EntryID.casefold()
                        if identity not in visited:
                            visited.add(identity)
                            pending.append(sub)
                            count += 1
                except Exception as exc:
                    log.debug("Tiefere Ordner konnten nicht vollständig gezählt werden: %s", exc)
            return count

        def walk(folder, abs_path: str, rel_path: str | None, depth: int, parent_id) -> dict:
            is_inbox = folder.EntryID == inbox_id
            if is_inbox:
                key, child_rel = INBOX_KEY, ""
            elif rel_path is not None:
                key, child_rel = rel_path, rel_path
            else:
                key, child_rel = abs_path, None
            children = []
            if depth < 8:
                for sub in folder.Folders:
                    try:
                        if getattr(sub, "DefaultItemType", OL_MAIL_ITEM_TYPE) != OL_MAIL_ITEM_TYPE:
                            continue
                        if include_ids and sub.StoreID.casefold() != store_id.casefold():
                            continue
                        name = sub.Name
                        sub_rel = (f"{child_rel}/{name}" if child_rel else name) if child_rel is not None else None
                        children.append(walk(sub, f"{abs_path}/{name}", sub_rel, depth + 1,
                                             folder.EntryID if include_ids else None))
                    except Exception as exc:  # noqa: BLE001 – Ordner ohne Zugriff überspringen
                        log.debug("Ordner übersprungen: %s", exc)
            row = {"name": folder.Name, "key": key, "children": children, "is_inbox": is_inbox}
            if include_ids:
                row.update(entry_id=folder.EntryID, store_id=folder.StoreID, is_sent=folder.EntryID == sent_id,
                           parent_entry_id=parent_id, root_entry_id=root_id,
                           omitted=hidden_mail_folders(folder) if depth == 8 else 0)
                if folder.EntryID.casefold() == deleted_id:
                    row["is_deleted"] = True
            return row

        tree = []
        for sub in root.Folders:
            try:
                if getattr(sub, "DefaultItemType", OL_MAIL_ITEM_TYPE) != OL_MAIL_ITEM_TYPE:
                    continue
                if include_ids and sub.StoreID.casefold() != store_id.casefold():
                    continue
                is_inbox = sub.EntryID == inbox_id
                tree.append(walk(sub, f"/{sub.Name}", "" if is_inbox else None, 1, root_id))
            except Exception as exc:  # noqa: BLE001
                log.debug("Ordner übersprungen: %s", exc)
        # Posteingang zuerst, dann alphabetisch
        tree.sort(key=lambda n: (not n["is_inbox"], n["name"].casefold()))
        return tree

    # ------------------------------------------------------------------ Lesen
    def fetch_cards(self) -> list[MailCard]:
        return self._call(self._fetch_cards)

    def _fetch_cards(self) -> list[MailCard]:
        cards: list[MailCard] = []
        seen: set[tuple[str, str]] = set()
        # Gesendete Elemente: nur Mails, die du selbst auf „Warten“ o. ä. gesetzt hast.
        # Archiv: nur Mails mit Status – so bleibt frisch Erledigtes in der Spalte sichtbar.
        archive = [self.config.archive_folder] if self.config.archive_folder else []
        for key in dict.fromkeys([INBOX_KEY, *self.config.project_folders, *archive, SENT_KEY]):
            folder = self._find_folder(key)
            if folder is None:
                continue  # fehlender Ordner wird beim Start gemeldet
            for card in self._read_folder(folder, key):
                identity = (card.store_id, card.entry_id)
                if identity not in seen:  # z. B. gleicher Ordner doppelt konfiguriert
                    seen.add(identity)
                    cards.append(card)
        return cards

    def folder_without_status(self, key: str, days: int, limit: int) -> list[MailCard]:
        """Ordneransicht: die neuesten Mails OHNE Status eines Projektordners (letzte `days` Tage,
        höchstens `limit`). Gelesen wird nur, wenn du den Ordner links anklickst."""
        return self._call(self._folder_without_status, key, days, limit)

    def _folder_without_status(self, key: str, days: int, limit: int) -> list[MailCard]:
        if key in (INBOX_KEY, SENT_KEY):
            return []
        folder = self._find_folder(key)
        if folder is None:
            return []
        store_id = folder.StoreID
        now = datetime.now()
        cutoff = now - timedelta(days=days)
        done_cutoff = now - timedelta(days=self.config.done_days)
        prefix = self.config.status_prefix
        items = folder.Items
        items.Sort("[ReceivedTime]", True)   # neueste zuerst
        cards: list[MailCard] = []
        for item in self._iterate(items, limit * 4):
            try:
                if item.Class != OL_MAIL_CLASS:
                    continue
                received = _naive(item.ReceivedTime)
                if received is not None and received < cutoff:
                    break
                if status_from_categories(parse_categories(item.Categories, self._sep), prefix) is not None:
                    continue   # steht ohnehin auf dem Board
            except Exception as exc:  # noqa: BLE001
                log.debug("Element übersprungen: %s", exc)
                continue
            card = self._safe_card(item, store_id, key, done_cutoff, False, unlisted=True)
            if card is not None:
                cards.append(card)
                if len(cards) >= limit:
                    break
        return cards

    def folder_mails(self, key: str, limit: int = 500) -> list[MailCard]:
        """Mails direkt in diesem Ordner, neueste zuerst, ohne Status-Filter."""
        return self._call(self._folder_mails, key, limit)

    def folder_mails_by_id(self, entry_id: str, store_id: str, key: str, limit: int) -> list[MailCard]:
        """Liest den angegebenen Ordner auch dann eindeutig, wenn sich sein Name geändert hat."""
        return self._call(
            lambda: self._read_folder_mails(self._ns.GetFolderFromID(entry_id, store_id), key, limit)
        )

    def _folder_mails(self, key: str, limit: int) -> list[MailCard]:
        return self._read_folder_mails(self._find_folder(key), key, limit)

    def _read_folder_mails(self, folder, key: str, limit: int) -> list[MailCard]:
        if folder is None:
            return []
        store_id = folder.StoreID
        done_cutoff = datetime.now() - timedelta(days=self.config.done_days)
        items = folder.Items
        items.Sort("[ReceivedTime]", True)  # neueste zuerst
        cards: list[MailCard] = []
        for item in self._iterate(items, max(limit * 2, limit)):
            # Alle Mails (mit und ohne Status) – Verteilen soll den gesamten Bestand sehen
            card = self._safe_card(item, store_id, key, done_cutoff, require_status=False, unlisted=True)
            if card is not None:
                cards.append(card)
                if len(cards) >= limit:
                    break
        return cards

    def folder_examples(self, key: str, limit: int = 12) -> list[tuple[str, str]]:
        """Betreff und Textanfang der neuesten Mails eines Ordners – für den KI-Vorschlag einer
        Ordnerbeschreibung (verschlüsselte Mails ohne Text)."""
        return self._call(self._folder_examples, key, limit)

    def _folder_examples(self, key: str, limit: int) -> list[tuple[str, str]]:
        folder = self._find_folder(key)
        if folder is None:
            return []
        items = folder.Items
        items.Sort("[ReceivedTime]", True)
        result = []
        for item in self._iterate(items, limit * 3):
            try:
                if item.Class != OL_MAIL_CLASS:
                    continue
                text = re.sub(r"\s+", " ", self._read_body(item)).strip()[:300]
                result.append((item.Subject or "", text))
            except Exception as exc:  # noqa: BLE001
                log.debug("Beispiel übersprungen: %s", exc)
            if len(result) >= limit:
                break
        return result

    def inbox_backlog(self, limit: int) -> list[MailCard]:
        """Die ältesten Mails im Posteingang – unabhängig von „Posteingang: letzte N Tage“ –
        für den Aufräum-Modus. Erledigtes wird übersprungen."""
        return self._call(self._inbox_backlog, limit)

    def _inbox_backlog(self, limit: int) -> list[MailCard]:
        folder = self._inbox()
        store_id = folder.StoreID
        done_cutoff = datetime.now() - timedelta(days=self.config.done_days)
        items = folder.Items
        items.Sort("[ReceivedTime]", False)   # älteste zuerst
        cards: list[MailCard] = []
        for item in self._iterate(items, limit * 4):   # Obergrenze, falls vieles übersprungen wird
            card = self._safe_card(item, store_id, INBOX_KEY, done_cutoff, require_status=False)
            if card is not None and card.status is not Status.ERLEDIGT:
                cards.append(card)
                if len(cards) >= limit:
                    break
        return cards

    def _status_filter(self) -> str:
        """Outlook-Filter für „hat eine der vier Statuskategorien“ – egal wie alt."""
        names = [status_category(s, self.config.status_prefix).replace("'", "''") for s in Status]
        return " OR ".join(f"[Categories] = '{n}'" for n in names)

    def _status_items(self, folder):
        """Alle Mails mit Statuskategorie in einem Ordner (über Items.Restrict).
        Fällt auf Durchsuchen zurück, falls Outlook den Filter ablehnt."""
        items = folder.Items
        try:
            restricted = items.Restrict(self._status_filter())
            restricted.Sort("[ReceivedTime]", True)
            return restricted, False
        except Exception as exc:  # noqa: BLE001
            log.warning("Filter auf Kategorien abgelehnt (%s) – durchsuche den Ordner", exc)
            items.Sort("[ReceivedTime]", True)
            return items, True

    def _read_folder(self, folder, key: str) -> list[MailCard]:
        """Liest einen Ordner in zwei Durchgängen:
        1. alle Mails MIT Status – unabhängig von Alter und Anzahl,
        2. nur im Posteingang: die neuesten Mails OHNE Status (gelten als „Offen“)."""
        cfg = self.config
        now = datetime.now()
        done_cutoff = now - timedelta(days=cfg.done_days)
        store_id = folder.StoreID
        cards: dict[str, MailCard] = {}

        items, unfiltered = self._status_items(folder)
        limit = MAX_STATUS_ITEMS * (4 if unfiltered else 1)
        for item in self._iterate(items, limit):
            card = self._safe_card(item, store_id, key, done_cutoff, require_status=True)
            if card is not None:
                cards[card.entry_id] = card

        if key == INBOX_KEY:
            cutoff = now - timedelta(days=cfg.inbox_days) if cfg.inbox_days else None
            items = folder.Items
            items.Sort("[ReceivedTime]", True)  # neueste zuerst
            for item in self._iterate(items, cfg.max_items_per_folder):
                card = self._safe_card(item, store_id, key, done_cutoff, require_status=False)
                if card is None or card.entry_id in cards:
                    continue
                if cutoff and card.received and card.received < cutoff:
                    break  # sortiert → alle weiteren sind älter
                cards[card.entry_id] = card
        return list(cards.values())

    @staticmethod
    def _iterate(items, limit: int):
        item = items.GetFirst()
        count = 0
        while item is not None and count < limit:
            count += 1
            yield item
            item = items.GetNext()

    def _safe_card(self, item, store_id, key, done_cutoff, require_status, unlisted=False):
        try:
            return self._card_from_item(item, store_id, key, done_cutoff, require_status, unlisted)
        except Exception as exc:  # noqa: BLE001 – einzelne kaputte Mail überspringen
            log.debug("Element übersprungen: %s", exc)
            return None

    def _card_from_item(self, item, store_id, key, done_cutoff, require_status=False,
                        unlisted=False) -> MailCard | None:
        """unlisted=True: Mail ohne Status aus einem Projektordner (Ordneransicht) – wird „Offen“,
        aber als `unlisted` markiert."""
        if item.Class != OL_MAIL_CLASS:
            return None
        prefix = self.config.status_prefix
        categories = parse_categories(item.Categories, self._sep)
        status = status_from_categories(categories, prefix)
        has_status = status is not None
        if status is None:
            if require_status or (key != INBOX_KEY and not unlisted):
                return None  # In Projektordnern nur Mails mit Status
            status = Status.OFFEN
        last_modified = _naive(item.LastModificationTime)
        details = self._details(item, last_modified)
        since = details["status_since"]
        if status is Status.ERLEDIGT:
            done_at = since or last_modified
            if done_at and done_at < done_cutoff:
                return None
        is_sent = key == SENT_KEY or self._is_mine(details["sender_email"])
        if is_sent and status is Status.WARTEN and "recipient_emails" not in details:
            details["recipient_emails"] = tuple(self._recipient_addresses(item))
        return MailCard(
            entry_id=item.EntryID,
            store_id=store_id,
            subject=item.Subject or "(kein Betreff)",
            sender=item.SenderName or "",
            received=_naive(item.ReceivedTime),
            folder_path=self._label(key),
            folder_key=key,
            status=status,
            keywords=keywords_from_categories(categories, prefix),
            preview=details["preview"],
            last_modified=last_modified,
            status_since=since,
            long_preview=details["long_preview"],
            attachments=list(details["attachments"]),
            sender_email=details["sender_email"],
            conversation_id=details["conversation_id"],
            is_sent=is_sent,
            recipients=details["recipients"],
            recipient_emails=list(details.get("recipient_emails", ())),
            body=details["body"],
            follow_up=details["follow_up"],
            snooze_until=details["snooze_until"],
            has_status=has_status,
            unlisted=unlisted and not has_status,
            note=details.get("note", ""),
            vorgang=details.get("vorgang", ""),
        )

    def _details(self, item, last_modified) -> dict:
        """Teure Felder (Text, Anhänge, eigenes Feld …) – zwischengespeichert, bis sich
        die Mail ändert. Beim Aktualisieren alle 30 s spart das viel Zeit."""
        key = (item.EntryID, last_modified, self.config.preview_chars)
        cached = self._preview_cache.get(key)
        if cached is not None:
            return cached
        if len(self._preview_cache) > 5000:
            self._preview_cache.clear()
        encrypted = self._is_encrypted(item)
        text = self._read_body(item)   # Text nur einmal lesen (R8)
        short, long = self._previews_from(text)
        if encrypted:
            short = long = ENCRYPTED_PREVIEW
        details = {
            "body": self._body_from(text),
            "preview": short,
            "long_preview": long,
            "attachments": () if encrypted else tuple(self._attachment_names(item)),
            "status_since": self._read_status_since(item),
            "follow_up": self._read_date_prop(item, FOLLOW_UP_PROP),
            "snooze_until": self._read_date_prop(item, SNOOZE_PROP),
            "note": self._read_text_prop(item, NOTE_PROP),
            "vorgang": self._read_text_prop(item, VORGANG_PROP),
            "sender_email": self._sender_address(item),   # bei Exchange: SMTP-Adresse (R1)
            "conversation_id": self._get(item, "ConversationID"),
            "recipients": self._get(item, "To"),
        }
        self._preview_cache[key] = details
        return details

    @staticmethod
    def _get(item, name: str) -> str:
        try:
            return str(getattr(item, name) or "")
        except Exception:  # noqa: BLE001
            return ""

    @staticmethod
    def _attachment_names(item) -> list[str]:
        try:
            atts = item.Attachments
            return [atts.Item(i).FileName for i in range(1, min(atts.Count, 10) + 1)]
        except Exception:  # noqa: BLE001
            return []

    @staticmethod
    def _read_date_prop(item, name: str) -> datetime | None:
        try:
            prop = item.UserProperties.Find(name)
            return _naive(prop.Value) if prop is not None and prop.Value else None
        except Exception:  # noqa: BLE001
            return None

    @staticmethod
    def _read_text_prop(item, name: str) -> str:
        try:
            prop = item.UserProperties.Find(name)
            return str(prop.Value or "") if prop is not None else ""
        except Exception:  # noqa: BLE001
            return ""

    @staticmethod
    def _write_date_prop(item, name: str, when: datetime | None) -> None:
        """Unsichtbares Datumsfeld an der Mail setzen (None = Feld entfernen).
        Die Felder sind nur für diese App und für niemanden sichtbar."""
        prop = item.UserProperties.Find(name)
        if when is None:
            if prop is not None:
                prop.Delete()
            return
        if prop is None:
            prop = item.UserProperties.Add(name, OL_DATETIME, False)
        prop.Value = when

    @classmethod
    def _read_status_since(cls, item) -> datetime | None:
        return cls._read_date_prop(item, STATUS_SINCE_PROP)

    @classmethod
    def _write_status_since(cls, item, when: datetime) -> None:
        """Merkt sich an der Mail, seit wann der Status gilt (für „wartet seit“ und die Erledigt-Frist)."""
        try:
            cls._write_date_prop(item, STATUS_SINCE_PROP, when)
        except Exception as exc:  # noqa: BLE001
            log.debug("Status-Datum nicht gespeichert: %s", exc)

    @staticmethod
    def _is_encrypted(item) -> bool:
        """Verschlüsselte S/MIME-Mail? Deren Text zu lesen kann nach Smartcard/PIN fragen –
        daher überspringen. Nur signierte Mails (…MultipartSigned) sind lesbar wie andere."""
        try:
            cls = str(item.MessageClass or "").casefold()
        except Exception:  # noqa: BLE001
            return False
        return cls.startswith("ipm.note.smime") and "multipartsigned" not in cls

    @classmethod
    def _read_body(cls, item) -> str:
        if cls._is_encrypted(item):
            return ""
        try:
            return item.Body or ""
        except Exception:  # noqa: BLE001
            return ""

    @staticmethod
    def _body_from(text: str) -> str:
        """Mailtext für die lokale KI (gekürzt)."""
        return text[:4000].replace("\r\n", "\n")

    @classmethod
    def _body(cls, item) -> str:
        return cls._body_from(cls._read_body(item))

    def _previews(self, item) -> tuple[str, str]:
        return self._previews_from(self._read_body(item))

    def _previews_from(self, body: str) -> tuple[str, str]:
        if not body:
            return "", ""
        raw = body[: LONG_PREVIEW_CHARS * 3].replace("\r\n", "\n").replace("\r", "\n")
        long = re.sub(r"[ \t]+", " ", raw)
        long = re.sub(r"\s*\n\s*\n\s*(\n\s*)*", "\n\n", long).strip()
        if len(long) > LONG_PREVIEW_CHARS:
            long = long[:LONG_PREVIEW_CHARS].rstrip() + " …"
        n = self.config.preview_chars
        flat = re.sub(r"\s+", " ", raw).strip()
        short = (flat[:n] + ("…" if len(flat) > n else "")) if n > 0 else ""
        return short, long

    def _is_mine(self, sender_email: str) -> bool:
        address = sender_email.strip().lower()
        return bool(address) and (address == self._me or address in self._my_addresses)

    # ------------------------------------------------------------------ Antworten außerhalb des Boards
    def incoming_since(self, since: datetime) -> list[IncomingMail]:
        """Eingegangene Mails seit `since` aus Posteingang und allen Board-/Ablageordnern – auch
        ohne Status. So werden Antworten erkannt, die eine Outlook-Regel direkt in einen
        Projektordner verschoben hat (dort stehen nur Mails mit Status auf dem Board)."""
        return self._call(self._incoming_since, since)

    def _incoming_since(self, since: datetime) -> list[IncomingMail]:
        result: list[IncomingMail] = []
        seen: set[str] = set()
        for key in dict.fromkeys([INBOX_KEY, *self.config.move_folders]):
            folder = self._find_folder(key)
            if folder is None:
                continue
            store_id = folder.StoreID
            items = folder.Items
            items.Sort("[ReceivedTime]", True)   # neueste zuerst
            for item in self._iterate(items, REPLY_SCAN_PER_FOLDER):
                try:
                    if item.Class != OL_MAIL_CLASS:
                        continue
                    received = _naive(item.ReceivedTime)
                    if received is None or received <= since:
                        break   # sortiert → alle weiteren sind älter
                    sender_email = self._sender_address(item)
                    entry_id = item.EntryID
                    if entry_id in seen or self._is_mine(sender_email):
                        continue
                    seen.add(entry_id)
                    result.append(IncomingMail(
                        entry_id=entry_id, store_id=store_id, subject=item.Subject or "",
                        sender=item.SenderName or "", sender_email=sender_email, received=received,
                        conversation_id=self._get(item, "ConversationID"), folder_key=key))
                except Exception as exc:  # noqa: BLE001
                    log.debug("Element übersprungen: %s", exc)
        return result

    # ------------------------------------------------------------------ Gesendet ohne Antwort
    def sent_without_reply(self, days: int) -> tuple[list[SentMail], dict]:
        """Gesendete Mails der letzten `days` Tage und – je Unterhaltung – der letzte
        Eingang aus Posteingang und Projektordnern. Die Auswertung macht waiting.py."""
        return self._call(self._sent_without_reply, days)

    def sent_mails(self, days: int) -> list[SentMail]:
        return self._call(self._sent_mails, days)

    def _sent_mails(self, days: int) -> list[SentMail]:
        cutoff = datetime.now() - timedelta(days=days)
        sent_folder = self._ns.GetDefaultFolder(OL_FOLDER_SENT)
        store_id = sent_folder.StoreID
        items = sent_folder.Items
        items.Sort("[SentOn]", True)
        sent: list[SentMail] = []
        for item in self._iterate(items, 2000):
            try:
                if item.Class != OL_MAIL_CLASS:
                    continue
                when = _naive(item.SentOn)
                if when is None or when < cutoff:
                    break
                short, _long = self._previews(item)
                sent.append(SentMail(
                    entry_id=item.EntryID, store_id=store_id,
                    subject=item.Subject or "(kein Betreff)", recipients=self._get(item, "To"),
                    sent=when, conversation_id=self._get(item, "ConversationID"), preview=short,
                ))
            except Exception as exc:  # noqa: BLE001
                log.debug("Gesendete Mail übersprungen: %s", exc)

        return sent

    def _sent_without_reply(self, days: int) -> tuple[list[SentMail], dict]:
        cutoff = datetime.now() - timedelta(days=days)
        sent = self._sent_mails(days)
        incoming: dict[str, datetime] = {}
        for key in dict.fromkeys([INBOX_KEY, *self.config.move_folders]):
            folder = self._find_folder(key)
            if folder is None:
                continue
            items = folder.Items
            items.Sort("[ReceivedTime]", True)
            for item in self._iterate(items, 2000):
                try:
                    if item.Class != OL_MAIL_CLASS:
                        continue
                    received = _naive(item.ReceivedTime)
                    if received is None or received < cutoff:
                        break
                    if self._is_mine(self._sender_address(item)):
                        continue
                    conv = self._get(item, "ConversationID")
                    if conv and (conv not in incoming or received > incoming[conv]):
                        incoming[conv] = received
                except Exception as exc:  # noqa: BLE001
                    log.debug("Element übersprungen: %s", exc)
        return sent, incoming

    # ------------------------------------------------------------------ Lernen
    def training_samples(self, per_folder: int = 300, max_days: int = 0) -> list[tuple[str, dict]]:
        """Die neuesten Mails jedes Lernordners als Lernbeispiele für die
        Ablage-Vorschläge: (Ordner-Schlüssel, Merkmale). max_days: ältere Mails auslassen (0 = egal)."""
        return self._call(self._training_samples, per_folder, max_days)

    def own_domains(self) -> set[str]:
        """Domains der eigenen Adressen (für Regel-Vorschläge: die eigene Firma ist kein Lieferant)."""
        return {a.rsplit("@", 1)[1] for a in {self._me, *self._my_addresses} if "@" in a}

    def _training_samples(self, per_folder: int, max_days: int = 0) -> list[tuple[str, dict]]:
        cutoff = datetime.now() - timedelta(days=max_days) if max_days else None
        samples = []
        for key in self.config.effective_suggestion_folders:
            folder = self._find_folder(key)
            if folder is None:
                continue
            items = folder.Items
            items.Sort("[ReceivedTime]", True)
            mail_count = 0
            for item in self._iterate(items, per_folder):
                try:
                    if item.Class != OL_MAIL_CLASS:
                        continue
                    if cutoff is not None:
                        received = _naive(item.ReceivedTime)
                        if received is not None and received < cutoff:
                            break   # neueste zuerst → der Rest ist älter
                    extra = {}
                    if self.config.embeddings_enabled and mail_count < self.config.embedding_samples:
                        extra = {"entry_id": self._get(item, "EntryID"), "body": self._body(item),
                                 "received": _naive(item.ReceivedTime)}
                    mail_count += 1
                    samples.append((key, {
                        **extra,
                        "sender_email": self._sender_address(item),
                        "sender_name": self._get(item, "SenderName"),
                        "subject": self._get(item, "Subject"),
                        "conversation_id": self._get(item, "ConversationID"),
                    }))
                except Exception as exc:  # noqa: BLE001
                    log.debug("Lernbeispiel übersprungen: %s", exc)
        return samples

    # ------------------------------------------------------------------ Schreiben
    def _get_item(self, entry_id: str, store_id: str):
        try:
            return self._ns.GetItemFromID(entry_id, store_id)
        except Exception as exc:  # noqa: BLE001
            if _hresult(exc) in _HR_DISCONNECTED or _hresult(exc) in _HR_BUSY:
                raise
            raise MailNotFound(
                "Die Mail wurde nicht gefunden – sie wurde vermutlich gelöscht oder verschoben."
            ) from exc

    def set_status(self, entry_id: str, store_id: str, status: Status, since: datetime | None = None) -> None:
        """Setzt den Status. `since` = seit wann er gilt (beim Rückgängigmachen das alte
        Datum, damit „wartet 8 Tage“ erhalten bleibt); sonst jetzt."""
        self._call(self._set_status, entry_id, store_id, status, since)

    def _set_status(self, entry_id: str, store_id: str, status: Status, since: datetime | None = None) -> None:
        item = self._get_item(entry_id, store_id)
        categories = parse_categories(item.Categories, self._sep)
        new = replace_status(categories, status, self.config.status_prefix)
        item.Categories = join_categories(new, self._sep)
        self._write_status_since(item, since or datetime.now().replace(microsecond=0))
        item.Save()

    def clear_status(self, entry_id: str, store_id: str) -> None:
        """Statuskategorie entfernen (Rückgängig bei einer Mail, die vorher keinen Status hatte)."""
        self._call(self._clear_status, entry_id, store_id)

    def _clear_status(self, entry_id: str, store_id: str) -> None:
        item = self._get_item(entry_id, store_id)
        prefix = self.config.status_prefix
        categories = parse_categories(item.Categories, self._sep)
        item.Categories = join_categories(keywords_from_categories(categories, prefix), self._sep)
        try:
            self._write_date_prop(item, STATUS_SINCE_PROP, None)
        except Exception as exc:  # noqa: BLE001
            log.debug("Status-Datum nicht entfernt: %s", exc)
        item.Save()

    def set_follow_up(self, entry_id: str, store_id: str, when: datetime | None) -> None:
        """Eigene Nachfass-Frist für eine wartende Mail (None = allgemeine Frist gilt wieder)."""
        self._call(self._set_date_field, entry_id, store_id, FOLLOW_UP_PROP, when)

    def set_snooze(self, entry_id: str, store_id: str, until: datetime | None) -> None:
        """Wiedervorlage: Karte bis zu diesem Tag ausblenden (None = aufheben)."""
        self._call(self._set_date_field, entry_id, store_id, SNOOZE_PROP, until)

    def _set_date_field(self, entry_id: str, store_id: str, name: str, when: datetime | None) -> None:
        item = self._get_item(entry_id, store_id)
        self._write_date_prop(item, name, when)
        item.Save()

    def set_note(self, entry_id: str, store_id: str, text: str) -> None:
        """Eigene Notiz zur Mail („Herr X ruft Do. zurück“) – leer = Notiz entfernen."""
        self._call(self._set_note, entry_id, store_id, text)

    def _set_note(self, entry_id: str, store_id: str, text: str) -> None:
        item = self._get_item(entry_id, store_id)
        text = (text or "").strip()[:MAX_NOTE_CHARS]
        prop = item.UserProperties.Find(NOTE_PROP)
        if not text:
            if prop is not None:
                prop.Delete()
        else:
            if prop is None:
                prop = item.UserProperties.Add(NOTE_PROP, OL_TEXT, False)
            prop.Value = text
        item.Save()

    def set_vorgang(self, entry_id: str, store_id: str, vorgang_id: str) -> None:
        """Vorgangs-ID an der Mail; leer = Feld entfernen."""
        self._call(self._set_vorgang, entry_id, store_id, vorgang_id)

    def _set_vorgang(self, entry_id: str, store_id: str, vorgang_id: str) -> None:
        item = self._get_item(entry_id, store_id)
        text = (vorgang_id or "").strip()
        prop = item.UserProperties.Find(VORGANG_PROP)
        if not text:
            if prop is not None:
                prop.Delete()
        else:
            if prop is None:
                prop = item.UserProperties.Add(VORGANG_PROP, OL_TEXT, False)
            prop.Value = text
        item.Save()

    def open_follow_up_draft(self, entry_id: str, store_id: str, text: str) -> None:
        """„Nachfassen“: Antwort an alle als Entwurf öffnen, der Text steht über dem Zitat.
        Es wird nichts gesendet – du prüfst und sendest selbst."""
        self._call(self._open_follow_up_draft, entry_id, store_id, text)

    def _open_follow_up_draft(self, entry_id: str, store_id: str, text: str) -> None:
        item = self._get_item(entry_id, store_id)
        draft = item.ReplyAll()
        _insert_text_above_quote(draft, text)
        draft.Display(False)
        try:
            draft.GetInspector.Activate()
        except Exception:  # noqa: BLE001
            pass

    def open_reply_draft(self, entry_id: str, store_id: str, reply_all: bool = False, text: str = "") -> None:
        """„Antworten“ vom Board: Entwurf in Outlook öffnen, nichts wird gesendet. Bei eigenen
        gesendeten Mails immer „Allen antworten“ – sonst ginge die Antwort an dich selbst.
        Mit `text` (KI-Antwortentwurf) steht dieser Text über dem Zitat."""
        self._call(self._open_reply_draft, entry_id, store_id, reply_all, text)

    def _open_reply_draft(self, entry_id: str, store_id: str, reply_all: bool, text: str = "") -> None:
        item = self._get_item(entry_id, store_id)
        mine = self._is_mine(self._sender_address(item))
        draft = item.ReplyAll() if reply_all or mine else item.Reply()
        if text:
            _insert_text_above_quote(draft, text)
        draft.Display(False)
        try:
            draft.GetInspector.Activate()
        except Exception:  # noqa: BLE001
            pass

    def set_keywords(self, entry_id: str, store_id: str, keywords: list[str],
                     previous: list[str] | None = None) -> list[str]:
        """Setzt die Schlagwörter einer Mail. Statuskategorien bleiben. Mit `previous` (Stand auf
        dem Board) wird nur die Änderung übernommen – in Outlook inzwischen vergebene Kategorien
        bleiben erhalten. Gibt die tatsächlich gesetzten Schlagwörter zurück."""
        return self._call(self._set_keywords, entry_id, store_id, keywords, previous)

    def _set_keywords(self, entry_id: str, store_id: str, keywords: list[str],
                      previous: list[str] | None = None) -> list[str]:
        prefix = self.config.status_prefix
        item = self._get_item(entry_id, store_id)
        categories = parse_categories(item.Categories, self._sep)
        if previous is not None:
            keywords = apply_keyword_change(keywords_from_categories(categories, prefix), previous, keywords)
        new = replace_keywords(categories, keywords, prefix)
        result = keywords_from_categories(new, prefix)
        for name in result:
            self._ensure_master_category(name)
        item.Categories = join_categories(new, self._sep)
        item.Save()
        return result

    @staticmethod
    def _child_key(parent_key: str, name: str) -> str:
        if parent_key in (INBOX_KEY, SENT_KEY):
            return name
        return f"{parent_key.rstrip('/')}/{name}"

    def create_folder(self, parent_key: str, name: str) -> str:
        """Legt einen direkten Unterordner an. Existiert der Name schon → vorhandenen Schlüssel."""
        return self._call(self._create_folder, parent_key, name)

    def _create_folder(self, parent_key: str, name: str) -> str:
        cleaned = (name or "").strip()
        if (not cleaned or "/" in cleaned or "\\" in cleaned or len(cleaned) > 80):
            raise ValueError(
                "Ordnername ungültig: leer, länger als 80 Zeichen oder enthält / bzw. \\."
            )
        parent = self._find_folder(parent_key)
        if parent is None:
            raise FolderNotFound(
                f"Den Ordner „{parent_key.lstrip('/')}“ gibt es in Outlook nicht (mehr)."
            )
        for sub in parent.Folders:
            if sub.Name.casefold() == cleaned.casefold():
                return self._child_key(parent_key, sub.Name)
        parent.Folders.Add(cleaned)
        return self._child_key(parent_key, cleaned)

    def move_folder(self, key: str, new_parent_key: str) -> str:
        """Verschiebt einen Ordner unter einen anderen Elternordner; gibt den neuen Schlüssel zurück."""
        return self._call(self._move_folder, key, new_parent_key)

    def _move_folder(self, key: str, new_parent_key: str) -> str:
        folder = self._find_folder(key)
        if folder is None:
            raise FolderNotFound(
                f"Den Ordner „{key.lstrip('/')}“ gibt es in Outlook nicht (mehr)."
            )
        parent = self._find_folder(new_parent_key)
        if parent is None:
            raise FolderNotFound(
                f"Den Ordner „{new_parent_key.lstrip('/')}“ gibt es in Outlook nicht (mehr)."
            )
        folder.MoveTo(parent)
        return self._child_key(new_parent_key, folder.Name)

    def direct_mail_count(self, key: str) -> int:
        """Anzahl Mails direkt in diesem Ordner (ohne Unterordner)."""
        return self._call(self._direct_mail_count, key)

    def _direct_mail_count(self, key: str) -> int:
        folder = self._find_folder(key)
        if folder is None:
            return 0
        n = 0
        items = folder.Items
        item = items.GetFirst()
        while item is not None:
            try:
                if getattr(item, "Class", None) == OL_MAIL_CLASS:
                    n += 1
            except Exception:  # noqa: BLE001
                pass
            item = items.GetNext()
        return n

    def move_to_folder(self, entry_id: str, store_id: str, key: str) -> MailCard | None:
        """Verschiebt eine Mail in ein gewähltes Ziel (oder zurück in den Posteingang).

        Mails ohne Status bekommen vorher „Offen“. Gibt die Karte mit der NEUEN
        EntryID zurück (sie kann sich beim Verschieben ändern), oder None bei
        ausgeblendeten alten „Erledigt“-Mails. Der Aufrufer blendet Karten aus
        reinen Ablageordnern aus; sichtbare Ordner-Aliase erhalten den Board-Schlüssel."""
        if not self.config.allow_move:
            raise MoveNotAllowed(
                "Verschieben ist ausgeschaltet. Einschalten unter Einstellungen → "
                "„Verschieben erlauben“."
            )
        return self._call(self._move_to_folder, entry_id, store_id, key)

    def _move_to_folder(self, entry_id: str, store_id: str, key: str) -> MailCard | None:
        if key != INBOX_KEY and key not in self.config.move_folders:
            raise FolderNotFound(f"„{key}“ ist kein konfigurierter Board- oder Ablageordner.")
        target = self._find_folder(key)
        if target is None:
            raise FolderNotFound(
                f"Den Ordner „{key.lstrip('/')}“ gibt es in Outlook nicht (mehr). "
                "Bitte unter Projektordner neu auswählen."
            )
        item = self._get_item(entry_id, store_id)

        prefix = self.config.status_prefix
        categories = parse_categories(item.Categories, self._sep)
        if status_from_categories(categories, prefix) is None:
            item.Categories = join_categories(replace_status(categories, Status.OFFEN, prefix), self._sep)
            self._write_status_since(item, datetime.now().replace(microsecond=0))
            item.Save()

        if item.Parent.EntryID == target.EntryID:
            moved = item  # liegt schon dort
        else:
            moved = item.Move(target)
        display_key = key
        visible_keys = [INBOX_KEY, *self.config.project_folders, SENT_KEY]
        if key not in visible_keys:
            identity = (target.EntryID, target.StoreID)
            for visible_key in visible_keys:
                visible_folder = self._find_folder(visible_key)
                if visible_folder is not None and (visible_folder.EntryID, visible_folder.StoreID) == identity:
                    display_key = visible_key
                    break
        done_cutoff = datetime.now() - timedelta(days=self.config.done_days)
        return self._card_from_item(moved, target.StoreID, display_key, done_cutoff)

    def open_mail(self, entry_id: str, store_id: str) -> None:
        self._call(self._open_mail, entry_id, store_id)

    def _open_mail(self, entry_id: str, store_id: str) -> None:
        item = self._get_item(entry_id, store_id)
        item.Display(False)
        try:
            # Fenster nach vorn holen – sonst öffnet es evtl. hinter dem Board
            item.GetInspector.Activate()
        except Exception:  # noqa: BLE001
            pass
