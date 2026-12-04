"""Project folder operations for the board's Outlook COM worker."""
from __future__ import annotations

from unicodedata import category

from .outlook_service import MailServiceError, OL_FOLDER_INBOX, OL_MAIL_ITEM_TYPE, _hresult
from .web_mail_writes import _uncertain_on_com_error

COMMANDS = frozenset({"project_create", "project_rename", "project_move", "outlook_folder_counts"})

_STANDARD_MAIL_FOLDERS = (3, 4, 5, OL_FOLDER_INBOX, 16, 23)
_NOT_FOUND = 0x8004010F
_DISP_EXCEPTION = 0x80020009
_ITEM_READ_ERRORS = {
    0x80004005, 0x80070005, 0x80030005, 0x80040102, 0x80040107, 0x80040108,
    0x80040109, _NOT_FOUND, 0x8004011B, 0x80020003, 0x80020005, _DISP_EXCEPTION,
}
_RECEIPT_UNCONFIRMED = "Outlook konnte den geänderten Ordner nicht bestätigen. Bitte aktualisieren und in Outlook prüfen."


def execute(service, command: str, args: dict, folders: dict[str, dict]) -> dict | list[dict]:
    """Run on the existing COM worker and return only serializable board data."""
    if command not in COMMANDS:
        raise ValueError("Unbekannter Outlook-Ordnerbefehl.")
    if command == "outlook_folder_counts":
        ids = args.get("folders")
        if ids is not None and (not isinstance(ids, list) or any(not isinstance(i, str) or not i for i in ids)):
            raise ValueError("Ungültige Outlook-Ordnerliste.")
        return service._call(_counts, service, ids, folders)

    name = _checked_name(args.get("name")) if command != "project_move" else None
    arg = "parent" if command == "project_create" else "folder"
    folder_id = _argument_id(args, arg)
    source = _argument_id(args, "source") if command == "project_move" else None
    target = _argument_id(args, "target") if command == "project_move" else None
    receipt, row, previous_id = service._call(
        _project, service, command, folders, folder_id, name, source, target,
    )
    _remember_folder(folders, previous_id, row)
    return receipt


def _argument_id(args: dict, name: str) -> str:
    value = args.get(name)
    if not isinstance(value, str) or not value:
        raise ValueError("Ungültige Outlook-Ordner-ID.")
    return value


def _checked_name(value: str) -> str:
    if isinstance(value, str):
        name = value.strip()
        if (
            name and "/" not in name and "\\" not in name
            and not any(category(char) in ("Cc", "Cs") for char in value)
            and len(value.encode("utf-8")) <= 255 and len(name.encode("utf-16-le")) <= 160
        ):
            return name
    raise ValueError("Bitte einen Ordnernamen mit 1 bis 80 Zeichen ohne Schrägstriche eingeben.")


def _identity(store_id: str, entry_id: str) -> str:
    return f"{store_id}-{entry_id}"


def _folder_id(folder) -> str:
    return _identity(folder.StoreID, folder.EntryID)


def _same(first: str, second: str) -> bool:
    return first.casefold() == second.casefold()


def _com_hresult(exc: Exception) -> int | None:
    result = _hresult(exc)
    if result is None:
        return None
    result &= 0xFFFFFFFF
    # Late-bound pywin32 calls can wrap Outlook's HRESULT in EXCEPINFO.
    details = exc.args[2] if len(exc.args) > 2 else None
    if result == _DISP_EXCEPTION and isinstance(details, tuple) and len(details) > 5:
        code = details[5]
        if isinstance(code, int) and code:
            return code & 0xFFFFFFFF
    return result


def _mail_folder(service, row: dict, store_id: str):
    if not _same(row["store_id"], store_id):
        raise MailServiceError("Bitte einen E-Mail-Ordner im Standardpostfach wählen.")
    folder = service._ns.GetFolderFromID(row["entry_id"], row["store_id"])
    if (
        folder is None or not _same(folder.StoreID, store_id) or not _same(folder.EntryID, row["entry_id"])
        or folder.DefaultItemType != OL_MAIL_ITEM_TYPE
    ):
        raise MailServiceError("Bitte einen E-Mail-Ordner im Standardpostfach wählen.")
    return folder


def _project_folder(service, folders: dict, folder_id: str, root):
    if _same(folder_id, _folder_id(root)):
        return root
    row = folders.get(folder_id)
    if row is None:
        row = next((value for key, value in folders.items() if _same(key, folder_id)), None)
    if row is None:
        raise MailServiceError("Dieser Ordner ist unbekannt. Bitte Outlook erneut verbinden.")
    return _mail_folder(service, row, root.StoreID)


def _protect_standard_folders(service, folder, root) -> None:
    folder_id = _folder_id(folder)
    if _same(folder_id, _folder_id(root)):
        raise MailServiceError("Der Postfachstamm ist geschützt.")
    for kind in _STANDARD_MAIL_FOLDERS:
        try:
            standard = service._ns.GetDefaultFolder(kind)
        except Exception as exc:
            if _com_hresult(exc) != _NOT_FOUND:
                raise
            continue
        if standard is not None and _same(folder_id, _folder_id(standard)):
            raise MailServiceError("Outlook-Standardordner sind geschützt.")


def _path(folder, inbox_id: str, root_id: str) -> str:
    parts = []
    entry_id = folder.EntryID
    while not (_same(entry_id, inbox_id) or _same(entry_id, root_id)):
        parts.append(folder.Name)
        folder = folder.Parent
        entry_id = folder.EntryID
    prefix = "" if _same(entry_id, inbox_id) else "/"
    return prefix + "/".join(reversed(parts))


def _project(service, command: str, folders: dict, folder_id: str, name: str | None,
             source: str | None, target: str | None) -> tuple[dict, dict, str | None]:
    inbox = service._ns.GetDefaultFolder(OL_FOLDER_INBOX)
    root = inbox.Parent
    folder = _project_folder(service, folders, folder_id, root)
    previous_id = previous_name = previous_parent = None
    if command == "project_create":
        if any(_same(child.Name, name) for child in folder.Folders):
            raise MailServiceError("Unter diesem Namen gibt es bereits einen Ordner.")
        expected_parent = _folder_id(folder)
        with _uncertain_on_com_error("Outlook konnte das Anlegen nicht bestätigen. Bitte den Ordnerbaum aktualisieren."):
            folder = folder.Folders.Add(name, OL_FOLDER_INBOX)
    else:
        _protect_standard_folders(service, folder, root)
        previous_id = _folder_id(folder)
        previous_name = folder.Name
        previous_parent = _folder_id(folder.Parent)
        if command == "project_rename":
            expected_parent = previous_parent
            with _uncertain_on_com_error("Outlook konnte das Umbenennen nicht bestätigen. Bitte den Ordnerbaum aktualisieren."):
                folder.Name = name
        else:
            if not _same(previous_parent, source):
                raise MailServiceError("Der Projektordner wurde inzwischen verschoben.")
            if _same(previous_parent, target):
                raise MailServiceError("Der Ordner liegt bereits im Ziel.")
            destination = _project_folder(service, folders, target, root)
            ancestor = destination
            while not _same(ancestor.EntryID, root.EntryID):
                if _same(ancestor.EntryID, folder.EntryID):
                    raise MailServiceError("Ein Ordner kann nicht in sich selbst verschoben werden.")
                ancestor = ancestor.Parent
            if any(_same(child.Name, previous_name) for child in destination.Folders):
                raise MailServiceError("Im Ziel existiert bereits ein gleichnamiger Ordner.")
            expected_parent = _folder_id(destination)
            with _uncertain_on_com_error("Outlook konnte das Verschieben nicht bestätigen. Bitte den Ordnerbaum aktualisieren."):
                folder.MoveTo(destination)
            # MoveTo returns no folder. COM can assign a new EntryID after the move.
            with _uncertain_on_com_error(_RECEIPT_UNCONFIRMED):
                folder = destination.Folders.Item(previous_name)

    with _uncertain_on_com_error(_RECEIPT_UNCONFIRMED):
        if folder is None or not _same(_folder_id(folder.Parent), expected_parent):
            raise MailServiceError(_RECEIPT_UNCONFIRMED)
        store_id, entry_id = folder.StoreID, folder.EntryID
        path = _path(folder, inbox.EntryID, root.EntryID)
        receipt = {
            "id": _identity(store_id, entry_id), "name": folder.Name, "path": path,
            "parentId": expected_parent, "previousName": previous_name,
            "previousParentId": previous_parent,
        }
        row = {
            "id": receipt["id"], "name": receipt["name"], "path": path, "key": path,
            "parentId": expected_parent, "rootId": _folder_id(root),
            "entry_id": entry_id, "store_id": store_id, "isInbox": False, "is_sent": False,
        }
    return receipt, row, previous_id


def _remember_folder(folders: dict[str, dict], previous_id: str | None, row: dict) -> None:
    previous = folders.pop(previous_id, None) if previous_id is not None else None
    if previous:
        old_key = previous["key"]
        prefix = old_key + "/"
        for child in folders.values():
            if child["store_id"] == row["store_id"] and child["key"].startswith(prefix):
                child["key"] = row["key"] + child["key"][len(old_key):]
                child["path"] = child["key"]
                if child.get("parentId") == previous_id:
                    child["parentId"] = row["id"]
    folders[row["id"]] = {**(previous or {}), **row}


def _listed_folders(tree: list[dict]):
    for row in tree:
        yield row
        yield from _listed_folders(row["children"])


def _counts(service, ids: list[str] | None, folders: dict[str, dict]) -> list[dict]:
    if ids is None:
        selected = _listed_folders(service._folder_tree(include_ids=True))
    else:
        by_id = {i.casefold(): row for i, row in folders.items()}
        selected = (by_id[i] for i in dict.fromkeys(i.casefold() for i in ids) if i in by_id)
    store_id = service._ns.GetDefaultFolder(OL_FOLDER_INBOX).StoreID
    result = []
    for row in selected:
        try:
            folder = _mail_folder(service, row, store_id)
        except MailServiceError:
            continue
        except Exception as exc:
            if _com_hresult(exc) not in _ITEM_READ_ERRORS:
                raise
            continue
        try:
            count = int(folder.Items.Count)
        except Exception as exc:
            if _com_hresult(exc) is None:
                raise
            count = None
        result.append({"id": _folder_id(folder), "count": count})
    return result
