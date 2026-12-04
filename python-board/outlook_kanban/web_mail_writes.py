"""Mail changes for the WebView board, on OutlookReader's COM thread."""
from __future__ import annotations

from contextlib import contextmanager
from datetime import date, datetime, time
import logging
import re

from .models import (
    Status,
    apply_keyword_change,
    join_categories,
    keywords_from_categories,
    parse_categories,
    replace_status,
    status_category,
    status_from_categories,
)
from .outlook_service import (
    FOLLOW_UP_PROP,
    MAX_NOTE_CHARS,
    NOTE_PROP,
    OL_CATEGORY_COLOR_NONE,
    OL_MAIL_CLASS,
    OL_MAIL_ITEM_TYPE,
    OL_TEXT,
    SNOOZE_PROP,
    STATUS_SINCE_PROP,
    MailServiceError,
    MoveNotAllowed,
    _hresult,
)

log = logging.getLogger(__name__)
_COMPOSITE_ID = re.compile(r"([0-9a-fA-F]{1,8192})-([0-9a-fA-F]{1,8192})")
_FIELDS = {"followUp": FOLLOW_UP_PROP, "snoozeUntil": SNOOZE_PROP, "note": NOTE_PROP}
_MISSING = "Mail oder Ordner nicht mehr vorhanden. Bitte aktualisieren."
_OTHER_FOLDER = "Die Mail befindet sich inzwischen in einem anderen Ordner. Bitte aktualisieren."
_INVALID_FOLDER = "Bitte einen E-Mail-Ordner im Standardpostfach wählen."
_CHANGE_UNCONFIRMED = "Outlook konnte die Änderung nicht bestätigen. Bitte aktualisieren und die Mail in Outlook prüfen."
_MOVE_UNCONFIRMED = "Outlook konnte das Verschieben nicht bestätigen. Bitte aktualisieren und den Ordner in Outlook prüfen."
_MOVED_WITHOUT_RECEIPT = "Die Mail wurde verschoben, aber Outlook hat ihre neue ID oder den Zielordner nicht bestätigt. Bitte aktualisieren."


def _text(args, key, *, optional=False):
    value = args.get(key)
    if isinstance(value, str) or (optional and value is None):
        return value
    raise ValueError("Ungültiger Outlook-Aufruf.")


def _identity(value):
    match = _COMPOSITE_ID.fullmatch(value) if isinstance(value, str) else None
    if match is None:
        raise ValueError("Ungültige Outlook-ID.")
    return match.groups()


def _same(left, right):
    return isinstance(left, str) and isinstance(right, str) and left.casefold() == right.casefold()


def _folder_identity(service, folder_id, folders):
    store_id, entry_id = _identity(folder_id)
    row = folders.get(folder_id)
    if row is None:
        row = next((row for key, row in folders.items() if _same(key, folder_id)), None)
    if row is None:
        raise MailServiceError(_MISSING)
    if not (_same(row["store_id"], store_id) and _same(row["entry_id"], entry_id)
            and _same(store_id, service._inbox().StoreID)):
        raise MailServiceError(_INVALID_FOLDER)
    return row["store_id"], row["entry_id"]


def _resolve(get_from_id, entry_id, store_id):
    try:
        result = get_from_id(entry_id, store_id)
    except Exception as exc:
        hresult = _hresult(exc)
        if hresult is not None and hresult & 0xFFFFFFFF == 0x8004010F:  # MAPI_E_NOT_FOUND
            raise MailServiceError(_MISSING) from exc
        raise
    if result is None:
        raise MailServiceError(_MISSING)
    return result


def _matches_folder(folder, store_id, entry_id):
    return (_same(getattr(folder, "StoreID", None), store_id)
            and _same(getattr(folder, "EntryID", None), entry_id)
            and getattr(folder, "DefaultItemType", None) == OL_MAIL_ITEM_TYPE)


def verified_folder(service, folder_id, folders):
    """Resolve a listed mail folder and verify its current Outlook identity."""
    store_id, entry_id = _folder_identity(service, folder_id, folders)
    folder = _resolve(service._ns.GetFolderFromID, entry_id, store_id)
    if not _matches_folder(folder, store_id, entry_id):
        raise MailServiceError(_INVALID_FOLDER)
    return folder


def verified_mail(service, mail_id, folder_id, folders):
    """Resolve a mail in its expected folder and the default Outlook store."""
    store_id, entry_id = _identity(mail_id)
    folder_store, folder_entry = _folder_identity(service, folder_id, folders)
    if not _same(store_id, folder_store):
        raise MailServiceError(_OTHER_FOLDER)
    item = _resolve(service._ns.GetItemFromID, entry_id, folder_store)
    if (getattr(item, "Class", None) != OL_MAIL_CLASS or not _same(getattr(item, "EntryID", None), entry_id)
            or not _matches_folder(getattr(item, "Parent", None), folder_store, folder_entry)):
        raise MailServiceError(_OTHER_FOLDER)
    return item


@contextmanager
def _uncertain_on_com_error(message):
    # Connection loss during a write leaves its outcome unknown. Avoid OutlookService's retry.
    try:
        yield
    except Exception as exc:
        if _hresult(exc) is None:
            raise
        log.warning("Outlook konnte den Schreibvorgang nicht bestätigen: %r", exc)
        raise MailServiceError(message) from exc


def _add_category(service, name, color):
    # A mail can carry a category even when its store forbids master-list changes.
    try:
        if not any(_same(category.Name, name) for category in service._ns.Categories):
            service._ns.Categories.Add(name, color)
    except Exception as exc:
        log.warning("Outlook-Kategorie konnte nicht in die Hauptliste aufgenommen werden: %r", exc)


def _read_property(item, name):
    prop = item.UserProperties.Find(name)
    return prop.Value if prop is not None else None


def _read_timestamp(item):
    value = _read_property(item, STATUS_SINCE_PROP)
    # pywin32 exposes Outlook's local wall time with a UTC marker.
    return value.replace(tzinfo=None) if isinstance(value, datetime) else None


def _parse_timestamp(value):
    if value == "":
        return None
    when = datetime.fromisoformat(value)
    return when.astimezone().replace(tzinfo=None) if when.tzinfo is not None else when


def _status_prefix(service):
    prefix = service.config.status_prefix
    if service._sep in prefix:
        raise ValueError("Das Statuspräfix darf das Outlook-Listentrennzeichen nicht enthalten.")
    return prefix


def _set_status(service, args, folders):
    mail_id, status = _text(args, "id"), _text(args, "status")
    try:
        new_status = Status(status) if status else None
    except ValueError:
        raise ValueError("Ungültiger Status.") from None
    since = _text(args, "since", optional=True)
    expected = _text(args, "expected", optional=True)
    expected_since = _text(args, "expectedSince", optional=True)
    prefix = _status_prefix(service)
    item = verified_mail(service, mail_id, _text(args, "folder"), folders)
    categories = parse_categories(item.Categories, service._sep)
    old_status = status_from_categories(categories, prefix)
    previous = old_status.value if old_status is not None else ""
    old_time = _read_timestamp(item)
    if expected is not None:
        try:
            matches_time = expected_since is None or _parse_timestamp(expected_since) == old_time
        except ValueError:
            matches_time = False
        if expected != previous or not matches_time:
            return {"conflict": True}
        if since is None:
            since = ""
    try:
        restored = _parse_timestamp(since) if since is not None and new_status is not None else None
    except ValueError:
        raise ValueError("Ungültiges Statusdatum.") from None
    current_time = old_time
    if previous != status or (since is not None and restored != old_time):
        keep = (replace_status(categories, new_status, prefix) if new_status is not None
                else keywords_from_categories(categories, prefix))
        if new_status is not None and since is None:
            restored = datetime.now().replace(microsecond=0)
        with _uncertain_on_com_error(_CHANGE_UNCONFIRMED):
            item.Categories = join_categories(keep, service._sep)
            service._write_date_prop(item, STATUS_SINCE_PROP, restored)
            item.Save()
            current_time = _read_timestamp(item)
        if new_status is not None:
            _add_category(service, status_category(new_status, prefix), service.config.outlook_color(new_status))
    return {"id": mail_id, "status": status, "previous": previous,
            "previousSince": old_time.isoformat() if old_time else "",
            "statusSince": current_time.isoformat() if current_time else ""}


def _set_field(service, args, folders):
    field, value = _text(args, "field"), _text(args, "value")
    if field not in _FIELDS:
        raise ValueError("Unbekanntes Mailfeld.")
    expected = _text(args, "expected", optional=True)
    is_note = field == "note"
    if is_note:
        if len(value.encode("utf-16-le", errors="surrogatepass")) // 2 > MAX_NOTE_CHARS:
            raise ValueError(f"Notizen dürfen höchstens {MAX_NOTE_CHARS} Zeichen lang sein.")
        when = None
    elif value:
        try:
            day = date.fromisoformat(value)
            if day.isoformat() != value:
                raise ValueError
        except ValueError:
            raise ValueError("Ungültiges Datum. Bitte JJJJ-MM-TT verwenden.") from None
        when = datetime.combine(day, time.min)
    else:
        when = None
    mail_id = _text(args, "id")
    item = verified_mail(service, mail_id, _text(args, "folder"), folders)
    name = _FIELDS[field]
    prop = item.UserProperties.Find(name)
    before = prop.Value if prop is not None else None
    previous = (str(before) if before is not None else "") if is_note else (
        before.date().isoformat() if isinstance(before, datetime) else ""
    )
    if expected is not None and expected != previous:
        return {"conflict": True}
    if value != previous:
        with _uncertain_on_com_error(_CHANGE_UNCONFIRMED):
            if not is_note:
                service._write_date_prop(item, name, when)
            elif value:
                if prop is None:
                    prop = item.UserProperties.Add(name, OL_TEXT, False)
                prop.Value = value
            elif prop is not None:
                prop.Delete()
            item.Save()
    return {"id": mail_id, "field": field, "value": value, "previous": previous}


def _tags(value, prefix, separator):
    if not isinstance(value, list):
        raise ValueError("Ungültige Kategorie.")
    names = {}
    reserved = prefix.casefold()
    for name in value:
        if not isinstance(name, str) or not name.strip() or separator in name:
            raise ValueError("Ungültige Kategorie.")
        name = name.strip()
        key = name.casefold()
        if key.startswith(reserved):
            raise ValueError("Ungültige Kategorie.")
        names.setdefault(key, name)
    return list(names.values())


def _set_tags(service, args, folders):
    prefix, separator = _status_prefix(service), service._sep
    previous_tags = _tags(args.get("previous"), prefix, separator)
    wanted = _tags(args.get("wanted"), prefix, separator)
    mail_id = _text(args, "id")
    item = verified_mail(service, mail_id, _text(args, "folder"), folders)
    categories = parse_categories(item.Categories, separator)
    previous = keywords_from_categories(categories, prefix)
    keep = apply_keyword_change(categories, previous_tags, wanted)
    if keep != categories:
        with _uncertain_on_com_error(_CHANGE_UNCONFIRMED):
            item.Categories = join_categories(keep, separator)
            item.Save()
        already_requested = {name.casefold() for name in previous_tags}
        for name in wanted:
            if name.casefold() not in already_requested:
                _add_category(service, name, OL_CATEGORY_COLOR_NONE)
    return {"id": mail_id, "tags": keywords_from_categories(keep, prefix), "previous": previous}


def _move(service, args, folders):
    source, target = _text(args, "source"), _text(args, "target")
    if _same(source, target):
        raise ValueError("Die Mail liegt schon im Zielordner.")
    destination = verified_folder(service, target, folders)
    destination_store, destination_entry = destination.StoreID, destination.EntryID
    item = verified_mail(service, _text(args, "id"), source, folders)
    with _uncertain_on_com_error(_MOVE_UNCONFIRMED):
        moved = item.Move(destination)
    with _uncertain_on_com_error(_MOVED_WITHOUT_RECEIPT):
        parent = getattr(moved, "Parent", None)
        entry_id = getattr(moved, "EntryID", None)
        if not _matches_folder(parent, destination_store, destination_entry) or not isinstance(entry_id, str):
            raise MailServiceError(_MOVED_WITHOUT_RECEIPT)
        new_id = f"{destination_store}-{entry_id}"
        if _COMPOSITE_ID.fullmatch(new_id) is None:
            raise MailServiceError(_MOVED_WITHOUT_RECEIPT)
    return {"id": new_id, "source": source, "target": target}


_HANDLERS = {
    "outlook_status": _set_status,
    "outlook_field": _set_field,
    "outlook_tags": _set_tags,
    "outlook_move": _move,
    "outlook_undo": _move,
}
COMMANDS = frozenset(_HANDLERS)


def execute(service, command, args, folders, *, allow_move=False):
    """Apply one board command. Move approval comes from the host session."""
    handler = _HANDLERS.get(command)
    if handler is None:
        raise ValueError("Unbekannter Outlook-Schreibbefehl.")
    if handler is _move and allow_move is not True:
        raise MoveNotAllowed("Bitte zuerst „Echte Mails verschieben erlauben“ aktivieren.")
    return service._call(handler, service, args, folders)
