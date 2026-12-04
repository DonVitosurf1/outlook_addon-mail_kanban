"""Ordnerhistorie durch den Python-Reader mit simuliertem Outlook lesen."""
import sys
from contextlib import nullcontext
from datetime import datetime, timedelta
from pathlib import Path

from python_fake_outlook import FakeComError, FakeFolder, FakeMail, FakeNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "python-board"))
from outlook_kanban.config import Config
from outlook_kanban.outlook_service import MailServiceError, OutlookService
from outlook_kanban.web_outlook import OutlookReader


class Namespace(FakeNamespace):
    def GetFolderFromID(self, entry_id, store_id):
        return next(f for f in self.root.Folders if (f.EntryID, f.StoreID) == (entry_id, store_id))

    def GetDefaultFolder(self, kind):
        return deleted if kind == 3 else super().GetDefaultFolder(kind)


old = datetime.now() - timedelta(days=100)
project, deleted = FakeFolder("Projekt"), FakeFolder("Gelöscht")
ns = Namespace([FakeMail("FF", "Fremde Mail", old)], root_folders=[project, deleted])
for folder, key in [(ns.root, "01"), (ns.inbox, "10"), (ns.sent, "11"), (project, "20"), (deleted, "30")]:
    folder.EntryID, folder.StoreID = key, "AA"
for key in ["03", "02", "01"]:
    project.add(FakeMail(key, key, old, "Status: Erledigt" if key == "02" else ""))
project.add(FakeMail("04", "Aktuell", datetime.now()))


def service(config):
    obj = OutlookService(config)
    obj._ns, obj._sep = ns, ";"
    return obj


with OutlookReader(Config(), service, nullcontext, writable=True) as reader:
    reader.read("outlook_folders", {})
    assert [row["id"] for row in reader.read("outlook_folder", {
        "folder": "AA-20", "inboxDays": 10, "doneDays": 1, "limit": 50})] == ["AA-04"]
    def page(cursor=None, limit=2):
        return reader.read("outlook_folder_page", {"folder": "AA-20", "limit": limit, "cursor": cursor})
    first = page()
    assert [row["id"] for row in first["cards"]] == ["AA-04", "AA-01"]
    assert first["next"]
    project._items = [mail for mail in project._items if mail.EntryID != "01"]
    second = page(first["next"])
    assert [row["id"] for row in second["cards"]] == ["AA-02", "AA-03"]
    assert second["cards"][0]["status"] == "Erledigt"
    assert second["next"] is None and second == page(first["next"])
    for args in [{"limit": 0}, {"limit": 51}, {"cursor": "ungültig"}]:
        try:
            page(**args)
        except (ValueError, MailServiceError):
            continue
        raise AssertionError(f"Ungültige Seite angenommen: {args}")

# Der alternative Hintergrundserver verwendet native Outlook-Kennungen.
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "outlook-server"))
from mailboard_server import OutlookBackend


class UnreadableMail(FakeMail):
    @property
    def Class(self):
        raise FakeComError(-2147024891)  # E_ACCESSDENIED


project.add(UnreadableMail("00", "Gesperrt", old))
server = OutlookBackend.__new__(OutlookBackend)
server._ns, server._store, server._sent_id = ns, "AA", ns.sent.EntryID
first = server.page("20", 2, None)
assert [row["id"] for row in first["cards"]] == ["04", "02"]
last = server.page("20", 2, first["next"])
assert [row["id"] for row in last["cards"]] == ["03"] and last["next"] is None
print("OK – Ordnerhistorie mit Zeitfenster, Erledigten, gleichen Zeiten und verschobener Fortsetzungsmail.")
