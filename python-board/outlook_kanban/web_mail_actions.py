"""Additional Outlook mail commands for the WebView2 board, run in its COM apartment."""
from __future__ import annotations

import ctypes
import re
from datetime import datetime, timedelta
from html import escape
from itertools import chain, groupby, islice
from operator import itemgetter

from .models import Status, keywords_from_categories, parse_categories, status_category, status_from_categories
from .outlook_service import (
    FOLLOW_UP_PROP,
    NOTE_PROP,
    OL_FOLDER_INBOX,
    OL_FOLDER_SENT,
    OL_FORMAT_HTML,
    OL_FORMAT_PLAIN,
    OL_MAIL_CLASS,
    SNOOZE_PROP,
    MailServiceError,
    OutlookClosed,
    OutlookService,
    _HR_BUSY,
    _HR_DISCONNECTED,
    _hresult,
)
from .web_mail_writes import _read_timestamp, _uncertain_on_com_error, verified_folder, verified_mail


COMMANDS = frozenset({
    "outlook_backlog", "outlook_training", "outlook_inbox", "outlook_thread", "outlook_sent_style",
    "outlook_body", "outlook_open", "outlook_draft", "outlook_compose", "outlook_connect", "outlook_sync_colors", "outlook_correspondence",
})
_DRAFT_METHODS = {"reply": "Reply", "reply-all": "ReplyAll", "follow-up": "ReplyAll", "forward": "Forward"}
_CURSOR = re.compile(r"([0-9]{1,19})\|([A-Za-z0-9]{1,8192})")
_TICKS_PER_SECOND = 10_000_000
_ITEM_READ_ERRORS = {
    0x80004005, 0x80070005, 0x80030005, 0x80040102, 0x80040107, 0x80040108,
    0x80040109, 0x8004010F, 0x8004011B, 0x80020003, 0x80020005, 0x80020009,
}
_STATUS_TABLE_MIN_ITEMS = 512
_TABLE_KEYWORDS = "urn:schemas-microsoft-com:office:office#Keywords"


def execute(service, command: str, args: dict, folders: dict):
    if command == "outlook_connect":
        return _connect(service)
    if command == "outlook_inbox":
        return service._call(_inbox, service)
    if command == "outlook_backlog":
        limit, cursor = args.get("limit"), args.get("cursor")
        after = _page_arguments(limit, cursor)
        return service._call(_backlog, service, limit, after)
    if command == "outlook_training":
        limit = _number(args.get("limit"), 5000)
        days = _number(args.get("days"), 36500)
        return service._call(_training, service, args.get("folder"), folders, limit, days)
    if command == "outlook_sent_style":
        return service._call(_sent_style, service)
    if command == "outlook_correspondence":
        days = _number(args.get("days", service.config.sent_days), 36500, minimum=1)
        ids = args.get("folders", [])
        if not isinstance(ids, list) or any(not isinstance(folder_id, str) for folder_id in ids):
            raise ValueError("Ungültige Outlook-Ordnerauswahl.")
        return service._call(_correspondence, service, ids, folders, days)
    if command == "outlook_sync_colors":
        colors = args.get("colors")
        if not isinstance(colors, list) or len(colors) != 4 or any(type(c) is not int or not 0 <= c <= 25 for c in colors):
            raise ValueError("Unbekannte Outlook-Farbe.")
        return service._call(_sync_colors, service, colors)

    if command == "outlook_compose":
        to = _compose_line(args.get("to", ""), 320)
        subject = _compose_line(args.get("subject", ""), 255)
        if not subject:
            raise ValueError("Bitte einen Betreff eingeben.")
        text = args.get("text", "")
        if not isinstance(text, str):
            raise ValueError("Ungültiger Entwurfstext.")
        return service._call(_compose, service, to, subject, text)

    mail_id, folder_id = args.get("id"), args.get("folder")
    if command == "outlook_body":
        return service._call(lambda: {"text": _body(verified_mail(service, mail_id, folder_id, folders))})
    if command == "outlook_thread":
        return service._call(_thread, service, mail_id, folder_id, folders)
    if command == "outlook_open":
        return service._call(_open, service, mail_id, folder_id, folders)
    if command == "outlook_draft":
        mode, text = args.get("mode"), args.get("text")
        if not isinstance(mode, str) or mode not in _DRAFT_METHODS:
            raise ValueError("Unbekannte Entwurfsart.")
        if not isinstance(text, str):
            raise ValueError("Ungültiger Entwurfstext.")
        return service._call(_draft, service, mail_id, folder_id, folders, mode, text)
    raise ValueError("Unbekannter Outlook-Befehl.")


def _compose_line(value: object, limit: int) -> str:
    if not isinstance(value, str):
        raise ValueError("Ungültiger Entwurf.")
    text = value.strip()
    if len(text) > limit or any(ord(char) < 32 or 127 <= ord(char) < 160 for char in text):
        raise ValueError("Ungültiger Entwurf.")
    return text


def _number(value, maximum: int, *, minimum: int = 0) -> int:
    if type(value) is not int or not minimum <= value <= maximum:
        raise ValueError("Ungültiger Grenzwert.")
    return value


def _item_read_error(exc: Exception) -> bool:
    result = _hresult(exc)
    return isinstance(exc, (AttributeError, PermissionError)) or (
        result is not None and (result & 0xFFFFFFFF) in _ITEM_READ_ERRORS
    )


def _local_time(value: datetime) -> datetime:
    # Outlook's COM dates represent local wall time. pywin32 can label them UTC.
    return value.replace(tzinfo=None)


def _iso(value: datetime | None) -> str:
    return _local_time(value).isoformat() if value else ""


def _received_iso(value: datetime) -> str:
    # The Tauri analysis and adopted-task IDs include Outlook's original date string.
    local = _local_time(value).astimezone().isoformat(timespec="microseconds")
    return local[:-6] + "0" + local[-6:]


def _identity(folder) -> tuple[str, str]:
    return folder.StoreID, folder.EntryID


def _body(item) -> str:
    try:
        kind = (getattr(item, "MessageClass", "") or "").casefold()
        if kind.startswith("ipm.note.smime") and "multipartsigned" not in kind:
            return ""
        return item.Body or ""
    except Exception as exc:
        if not _item_read_error(exc):
            raise
        return ""


def _attachments(item) -> list[str]:
    result = []
    try:
        attachments = item.Attachments
        for index in range(1, attachments.Count + 1):
            result.append(attachments.Item(index).FileName)
    except Exception as exc:
        if not _item_read_error(exc):
            raise
    return result


def _categories(service, item) -> list[str]:
    return parse_categories(item.Categories, service._sep)


def _envelope(item, store_id: str, folder_id: str, when: datetime, sender_email: str, entry_id: str) -> dict:
    return {
        "id": f"{store_id}-{entry_id}", "folderId": f"{store_id}-{folder_id}",
        "subject": item.Subject or "", "sender": item.SenderName or "",
        "senderEmail": "" if sender_email.startswith("/") else sender_email,
        "received": _received_iso(when), "conversationId": item.ConversationID or "",
    }


def _mail_fields(service, item, categories: list[str]) -> dict:
    return {
        "body": _body(item)[:1500], "tags": keywords_from_categories(categories, service.config.status_prefix),
        "attachments": _attachments(item),
    }


def _delivery_fields(service, item, is_sent: bool, status: Status | None, status_since: datetime | None) -> dict:
    return {
        "status": (status or Status.OFFEN).value, "hasStatus": status is not None, "isSent": is_sent,
        "recipients": service._get(item, "To") if is_sent else "",
        "recipientEmails": service._recipient_addresses(item) if is_sent else [],
        "statusSince": _iso(status_since),
    }


def _card(service, item, folder, folder_identity, folder_is_sent, categories, status, *,
          entry_id, received, status_since) -> dict:
    store_id, folder_id = folder_identity
    sender_email = service._sender_address(item)
    row = _envelope(item, store_id, folder_id, received, sender_email, entry_id)
    row.update(_mail_fields(service, item, categories))
    is_sent = folder_is_sent or service._is_mine(sender_email)
    follow_up = service._read_date_prop(item, FOLLOW_UP_PROP)
    snooze_until = service._read_date_prop(item, SNOOZE_PROP)
    row.update(_delivery_fields(service, item, is_sent, status, status_since))
    row.update(
        storeId=store_id, folder=folder.Name, subject=row["subject"] or "(ohne Betreff)",
        followUp=follow_up.date().isoformat() if follow_up else "",
        snoozeUntil=snooze_until.date().isoformat() if snooze_until else "",
        note=service._read_text_prop(item, NOTE_PROP),
    )
    return row


def _inbox(service) -> list[dict]:
    return board_rows(service, service._inbox(), is_inbox=True, inbox_days=60, done_days=14, limit=500)


def _read_cards(service, folder, folder_identity, items, cutoff, done_cutoff, *,
                is_sent=False, require_status=False, seen=None):
    if seen is None:
        seen = set()
    for item in items:
        try:
            if item.Class != OL_MAIL_CLASS:
                continue
            if cutoff:
                received = item.ReceivedTime
                if _local_time(received) < cutoff:
                    break
            entry_id = item.EntryID
            entry_key = entry_id.casefold()
            if entry_key in seen:
                continue
            categories = _categories(service, item)
            status = status_from_categories(categories, service.config.status_prefix)
            if require_status and status is None:
                continue
            status_since = _read_timestamp(item)
            if done_cutoff and status is Status.ERLEDIGT and (status_since or _local_time(item.LastModificationTime)) < done_cutoff:
                continue
            if not cutoff:
                received = item.ReceivedTime
            row = _card(service, item, folder, folder_identity, is_sent, categories, status,
                        entry_id=entry_id, received=received, status_since=status_since)
            seen.add(entry_key)
            yield row
        except Exception as exc:
            if not _item_read_error(exc):
                raise


def _table_status_items(service, folder, folder_identity, items, scan):
    """Bulk-read candidates when the store refused the normal category restriction."""
    try:
        get_table = folder.GetTable
        count = items.Count
        if count < _STATUS_TABLE_MIN_ITEMS:
            return None
        prefix, separator = service.config.status_prefix, service._sep
        if any(len(status_category(status, prefix).encode("utf-16-le")) >= 254 for status in Status):
            return None  # Table strings may be truncated at 255 bytes.

        table = get_table()
        columns = table.Columns
        columns.RemoveAll()
        columns.Add("EntryID")
        columns.Add("ReceivedTime")
        columns.Add(_TABLE_KEYWORDS)
        table.Sort("[ReceivedTime]", True)
        size = min(count, scan + 1)
        data = table.GetArray(size)
        if not isinstance(data, tuple) or len(data) != 3:
            return None
        if any(not isinstance(column, tuple) or len(column) != size for column in data):
            return None

        candidates = []
        ids = set()
        previous = None
        for index, (entry_id, received, keywords) in enumerate(zip(*data)):
            if not isinstance(entry_id, str) or not entry_id or not isinstance(received, datetime):
                return None
            key, when = entry_id.casefold(), _local_time(received)
            # Outlook only documents the sort key. Keep the Items order for ties,
            # including a tie which crosses the configured scan limit.
            if key in ids or (previous is not None and when >= previous):
                return None
            ids.add(key)
            previous = when
            if keywords is None:
                continue
            if not isinstance(keywords, tuple) or any(
                not isinstance(word, str) or len(word.encode("utf-16-le")) >= 254 for word in keywords
            ):
                return None
            if index < scan:
                categories = parse_categories(separator.join(keywords), separator)
                if (status := status_from_categories(categories, prefix)) is not None:
                    candidates.append((entry_id, when, status))

        if not candidates:
            return None  # An empty column cannot establish that this provider supplied keywords.
        store_id, folder_id = folder_identity
        folder_key = store_id.casefold(), folder_id.casefold()
        live = []
        for entry_id, when, status in candidates:
            item = service._ns.GetItemFromID(entry_id, store_id)
            if (item is None or item.EntryID.casefold() != entry_id.casefold()
                    or tuple(value.casefold() for value in _identity(item.Parent)) != folder_key
                    or _local_time(item.ReceivedTime) != when
                    or status_from_categories(_categories(service, item), prefix) is not status):
                return None
            live.append(item)
        return live
    except Exception as exc:
        # The optional path may be missing, refused or affected by a move/deletion.
        code = _hresult(exc)
        if isinstance(exc, (AttributeError, NotImplementedError, PermissionError)) or (
            code is not None and code not in _HR_BUSY and code not in _HR_DISCONNECTED
        ):
            return None
        raise


def board_rows(service, folder, *, is_inbox: bool, inbox_days: int, done_days: int, limit: int) -> list[dict]:
    """Read status cards and optionally recent inbox mail from a verified COM folder."""
    now = datetime.now()
    cutoff = now - timedelta(days=inbox_days) if inbox_days else None
    done_cutoff = now - timedelta(days=done_days)
    folder_identity = _identity(folder)
    folder_is_sent = not is_inbox and folder_identity == _identity(service._ns.GetDefaultFolder(OL_FOLDER_SENT))
    seen: set[str] = set()

    tracked, unfiltered = service._status_items(folder)
    scan = 20000 if unfiltered else 5000
    candidates = _table_status_items(service, folder, folder_identity, tracked, scan) if unfiltered else None
    if candidates is None:
        if unfiltered:
            # Resolve a current collection if an item may have moved during bulk lookup.
            tracked = folder.Items
            tracked.Sort("[ReceivedTime]", True)
        candidates = service._iterate(tracked, scan)
    result = list(_read_cards(service, folder, folder_identity, candidates, None, done_cutoff,
                              is_sent=folder_is_sent, require_status=True, seen=seen))
    if is_inbox and limit:
        newest = folder.Items
        newest.Sort("[ReceivedTime]", True)
        result.extend(_read_cards(service, folder, folder_identity, service._iterate(newest, limit),
                                  cutoff, done_cutoff, seen=seen))
    return result


def folder_rows(service, folder, *, inbox_days: int, done_days: int, limit: int) -> list[dict]:
    """Read recent cards from a selected, verified COM folder, including mail without status."""
    if not limit:
        return []
    now = datetime.now()
    cutoff = now - timedelta(days=inbox_days) if inbox_days else None
    done_cutoff = now - timedelta(days=done_days)
    folder_identity = _identity(folder)
    is_sent = folder_identity == _identity(service._ns.GetDefaultFolder(OL_FOLDER_SENT))
    items = folder.Items
    items.Sort("[ReceivedTime]", True)
    cards = _read_cards(service, folder, folder_identity, service._iterate(items, limit * 4),
                        cutoff, done_cutoff, is_sent=is_sent)
    return list(islice(cards, limit))


def _correspondence(service, ids, folders, days: int) -> dict:
    cutoff = datetime.now() - timedelta(days=days)
    inbox, sent = service._inbox(), service._ns.GetDefaultFolder(OL_FOLDER_SENT)
    selected = {}
    folder_ids = {value.casefold(): value for value in ids}
    for folder_id in folder_ids.values():
        folder = verified_folder(service, folder_id, folders)
        selected[_identity(folder)] = folder
    selected.setdefault(_identity(inbox), inbox)
    sent_id = _identity(sent)
    selected.setdefault(sent_id, sent)

    result = {"incoming": [], "sent": []}
    for identity, folder in selected.items():
        store_id, entry_id = identity
        folder_name = folder.Name
        is_sent = identity == sent_id
        key, date_field = ("sent", "SentOn") if is_sent else ("incoming", "ReceivedTime")
        items = folder.Items
        items.Sort(f"[{date_field}]", True)
        for item in service._iterate(items, 2000):
            if item.Class != OL_MAIL_CLASS:
                continue
            when = _local_time(getattr(item, date_field))
            if when < cutoff:
                break
            sender_email = service._sender_address(item)
            if not is_sent and service._is_mine(sender_email):
                continue
            status = status_from_categories(_categories(service, item), service.config.status_prefix)
            row = _envelope(item, store_id, entry_id, when, sender_email, item.EntryID)
            row.update(_delivery_fields(service, item, is_sent, status, _read_timestamp(item)))
            row.update(storeId=store_id, folder=folder_name)
            result[key].append(row)
    return result


def _page_arguments(limit, cursor, *, pattern=_CURSOR) -> tuple[datetime, str] | None:
    if limit is None and cursor is None:
        return None
    if type(limit) is not int or not 1 <= limit <= 5000:
        raise ValueError("Ungültige Seite für den Rückstand.")
    if cursor is None:
        return None
    match = pattern.fullmatch(cursor) if isinstance(cursor, str) else None
    if not match:
        raise ValueError("Ungültiger Fortsetzungspunkt.")
    try:
        return datetime.min + timedelta(microseconds=int(match[1]) // 10), match[2]
    except OverflowError as exc:
        raise ValueError("Ungültiger Fortsetzungspunkt.") from exc


def _page_cursor(when: datetime, entry_id: str) -> str:
    delta = when - datetime.min
    ticks = (delta.days * 86400 + delta.seconds) * _TICKS_PER_SECOND + delta.microseconds * 10
    return f"{ticks}|{entry_id}"


def _outlook_date(when: datetime) -> str:
    # Outlook's Jet date filter expects the user's Windows date and time formats.
    if hasattr(ctypes, "windll"):
        # SYSTEMTIME fields: year, month, weekday, day, hour, minute, second, milliseconds.
        stamp = (ctypes.c_ushort * 8)(when.year, when.month, 0, when.day, when.hour, when.minute, 0, 0)
        date, time = ctypes.create_unicode_buffer(128), ctypes.create_unicode_buffer(128)
        kernel = ctypes.windll.kernel32
        if (kernel.GetDateFormatW(0x0400, 1, stamp, None, date, len(date))
                and kernel.GetTimeFormatW(0x0400, 2, stamp, None, time, len(time))):
            return f"{date.value} {time.value}"
    return when.strftime("%Y-%m-%d %H:%M")


def _backlog(service, limit: int | None, after: tuple[datetime, str] | None):
    inbox = service._inbox()
    items = inbox.Items
    if limit is None:
        items.Sort("[ReceivedTime]", False)
        cards = []
        for item in service._iterate(items, 1200):
            row = _backlog_card(service, item, inbox)
            if row is not None:
                cards.append(row)
                if len(cards) == 300:
                    break
        return cards

    if after is not None and after[0] >= datetime.min + timedelta(minutes=1):
        start = _outlook_date(after[0] - timedelta(minutes=1)).replace("'", "''")
        try:
            restricted = items.Restrict(f"[ReceivedTime] >= '{start}'")
        except Exception as exc:
            if _hresult(exc) is None and not _item_read_error(exc):
                raise
        else:
            page = _backlog_page(service, inbox, restricted, limit, after, restricted=True)
            if page is not None:
                return page
    return _backlog_page(service, inbox, items, limit, after)


def _backlog_card(service, item, inbox) -> dict | None:
    try:
        if item.Class == OL_MAIL_CLASS:
            categories = _categories(service, item)
            status = status_from_categories(categories, service.config.status_prefix)
            if status is not Status.ERLEDIGT:
                return _card(service, item, inbox, _identity(inbox), False, categories, status,
                             entry_id=item.EntryID, received=item.ReceivedTime, status_since=_read_timestamp(item))
    except Exception as exc:
        if not _item_read_error(exc):
            raise
    return None


def _received_rows(service, items):
    for item in service._iterate(items, items.Count):
        try:
            when, entry_id = _local_time(item.ReceivedTime), item.EntryID
        except Exception as exc:
            if not _item_read_error(exc):
                raise
        else:
            if entry_id:
                yield when, entry_id, item


def _ordered_backlog(rows, after):
    if after is not None:
        rows = (row for row in rows if row[:2] > after)
    for _, group in groupby(rows, itemgetter(0)):
        yield from sorted(group, key=itemgetter(1))


def folder_history(rows, limit, after, read_card):
    """rows is sorted by descending Outlook time. EntryID orders each group of ties."""
    cards = []
    last = None
    for when, group in groupby(rows, itemgetter(0)):
        if after and when > after[0]:
            continue
        previous_id = None
        for _, entry_id, item in sorted(group, key=itemgetter(1)):
            if entry_id == previous_id or (after and when == after[0] and entry_id <= after[1]):
                continue
            previous_id = entry_id
            try:
                card = read_card(item)
            except Exception as exc:
                if not _item_read_error(exc):
                    raise
                continue
            if card is None:
                continue
            if len(cards) == limit:
                return {"cards": cards, "next": _page_cursor(*last)}
            cards.append(card)
            last = when, entry_id
    return {"cards": cards, "next": None}


def folder_history_rows(folder, after):
    def sorted_rows(items):
        items.Sort("[ReceivedTime]", True)
        return _received_rows(OutlookService, items)

    items = folder.Items
    if after and after[0] < datetime.max - timedelta(minutes=1):
        end = _outlook_date(after[0] + timedelta(minutes=1)).replace("'", "''")
        try:
            rows = sorted_rows(items.Restrict(f"[ReceivedTime] <= '{end}'"))
            first = next(rows, None)
            if first and first[0] >= after[0]:
                return chain((first,), rows)
        except Exception as exc:
            if not _item_read_error(exc) and _hresult(exc) != -2147024809:  # E_INVALIDARG (Jet-Filter)
                raise
    return sorted_rows(items)


def folder_page(service, folder_id, folders, limit, cursor):
    limit = _number(limit, 50, minimum=1)
    after = _page_arguments(limit, cursor)
    folder = verified_folder(service, folder_id, folders)
    identity = _identity(folder)
    is_sent = identity == _identity(service._ns.GetDefaultFolder(OL_FOLDER_SENT))

    def read_card(item):
        return next(_read_cards(service, folder, identity, (item,), None, None, is_sent=is_sent), None)

    return folder_history(folder_history_rows(folder, after), limit, after, read_card)


def _backlog_page(service, inbox, items, limit, after, *, restricted=False) -> dict | None:
    items.Sort("[ReceivedTime]", False)
    rows = _received_rows(service, items)
    if restricted:
        first = next(rows, None)
        # A date parsed in the wrong locale may skip candidates at the cursor's time.
        if first is None or first[0] > after[0]:
            return None
        rows = chain((first,), rows)
    ordered = _ordered_backlog(rows, after)
    cards = []
    cursor = None
    for scanned, (when, entry_id, item) in enumerate(ordered, 1):
        card = _backlog_card(service, item, inbox)
        if card is not None:
            cards.append(card)
        if len(cards) == limit or scanned == limit * 4:
            if next(ordered, None) is not None:
                cursor = _page_cursor(when, entry_id)
            break
    return {"cards": cards, "next": cursor}


def _training(service, folder_id, folders, limit, days) -> list[dict]:
    folder = verified_folder(service, folder_id, folders)
    if not limit:
        return []
    store_id, entry_id = _identity(folder)
    items = folder.Items
    items.Sort("[ReceivedTime]", True)
    cutoff = datetime.now() - timedelta(days=days) if days else None
    rows = []
    for item in service._iterate(items, limit * 3):
        if item.Class != OL_MAIL_CLASS:
            continue
        received = item.ReceivedTime
        if cutoff and _local_time(received) < cutoff:
            break
        row = _envelope(item, store_id, entry_id, received, service._sender_address(item), item.EntryID)
        row.update(_mail_fields(service, item, _categories(service, item)))
        rows.append(row)
        if len(rows) == limit:
            break
    return rows


def _thread(service, mail_id, folder_id, folders) -> list[dict]:
    mail = verified_mail(service, mail_id, folder_id, folders)
    conversation = (mail.ConversationID or "").strip().casefold()
    if not conversation:
        return []
    when = _local_time(mail.ReceivedTime)
    inbox, sent = service._inbox(), service._ns.GetDefaultFolder(OL_FOLDER_SENT)
    sent_id = _identity(sent)
    seen_folders = set()
    seen_mails = {mail.EntryID.casefold()}
    hits = []
    for folder in (inbox, sent, mail.Parent):
        identity = _identity(folder)
        if identity in seen_folders:
            continue
        seen_folders.add(identity)
        hits.extend(_thread_hits(service, folder, identity == sent_id, conversation, when, seen_mails))
    hits.sort(key=itemgetter(0), reverse=True)
    return [row for _, row in hits[:3]]


def _thread_hits(service, folder, is_sent, conversation, before, seen):
    try:
        items = folder.Items
        items.Sort("[ReceivedTime]", True)
        hits = 0
        for item in service._iterate(items, items.Count):
            try:
                if item.Class != OL_MAIL_CLASS or (item.ConversationID or "").strip().casefold() != conversation:
                    continue
                when = _local_time(item.ReceivedTime)
                entry_id = item.EntryID.casefold()
                if when >= before or entry_id in seen:
                    continue
                direction = "gesendet" if is_sent or service._is_mine(service._sender_address(item)) else "eingegangen"
                text = _body(item)
                seen.add(entry_id)
                yield when, {"direction": direction, "text": text}
                hits += 1
                if hits == 3:
                    return
            except Exception as exc:
                if not _item_read_error(exc):
                    raise
    except Exception as exc:
        if _hresult(exc) != -2147024891 and not isinstance(exc, PermissionError):
            raise


def _sent_style(service) -> list[dict]:
    rows = []
    try:
        items = service._ns.GetDefaultFolder(OL_FOLDER_SENT).Items
        items.Sort("[SentOn]", True)
        for item in service._iterate(items, items.Count):
            try:
                text = _body(item)[:1500] if item.Class == OL_MAIL_CLASS else ""
                if text:
                    rows.append({"to": (item.To or "").strip(), "subject": item.Subject or "", "text": text})
                    if len(rows) == 30:
                        break
            except Exception as exc:
                if not _item_read_error(exc):
                    raise
    except Exception as exc:
        if _hresult(exc) != -2147024891 and not isinstance(exc, PermissionError):
            raise
    return rows


def _show_inbox(app, inbox) -> None:
    if app.Explorers.Count == 0:
        inbox.Display()


def _connect(service) -> None:
    try:
        service._call(lambda: _show_inbox(service._app, service._inbox()))
    except OutlookClosed:
        # Explicit Connect may create an Outlook instance. Reads only attach to a running one.
        from win32com.client import Dispatch

        app = Dispatch("Outlook.Application")
        _show_inbox(app, app.GetNamespace("MAPI").GetDefaultFolder(OL_FOLDER_INBOX))


def _open(service, mail_id, folder_id, folders) -> None:
    verified_mail(service, mail_id, folder_id, folders).Display(False)


def _compose(service, to: str, subject: str, text: str) -> None:
    with _uncertain_on_com_error("Outlook konnte den Entwurf nicht bestätigen. Bitte in Outlook prüfen."):
        draft = service._app.CreateItem(0)
        if to:
            draft.To = to
        draft.Subject = subject
        draft.Display(False)
        if text:
            _draft_text(draft, text)


def _draft(service, mail_id, folder_id, folders, mode, text) -> None:
    item = verified_mail(service, mail_id, folder_id, folders)
    with _uncertain_on_com_error("Outlook konnte den Entwurf nicht bestätigen. Bitte in Outlook prüfen."):
        draft = getattr(item, _DRAFT_METHODS[mode])()
        if text:
            _draft_text(draft, text)
        draft.Display(False)


def _draft_text(draft, text: str) -> None:
    body_format = draft.BodyFormat
    if body_format == OL_FORMAT_PLAIN:
        draft.Body = text + "\r\n\r\n" + (draft.Body or "")
    elif body_format == OL_FORMAT_HTML:
        html = draft.HTMLBody or "<html><body></body></html>"
        body = re.search(r"<body\b[^>]*>", html, flags=re.IGNORECASE)
        if not body:
            raise MailServiceError("Der HTML-Entwurf konnte nicht befüllt werden.")
        paragraphs = "".join(
            f"<p>{escape(line) or '&nbsp;'}</p>" for line in text.replace("\r\n", "\n").split("\n")
        )
        draft.HTMLBody = html[:body.end()] + paragraphs + html[body.end():]
    else:
        raise MailServiceError("Outlook kann diesen Entwurfstyp nicht mit Text befüllen.")


def _sync_colors(service, colors: list[int]) -> list[dict]:
    categories = service._ns.Categories
    existing = {category.Name.casefold(): category for category in categories}
    with _uncertain_on_com_error("Outlook konnte die Kategoriefarben nicht bestätigen. Bitte in Outlook prüfen."):
        for status, color in zip(Status.ordered(), colors):
            name = status_category(status, service.config.status_prefix)
            category = existing.get(name.casefold())
            if category is None:
                categories.Add(name, color)
            elif category.Color != color:
                category.Color = color
        return [{"name": category.Name, "color": int(category.Color or 0)} for category in categories]
