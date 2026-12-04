"""Echter Browser und Python-HTTP-Host mit simuliertem Outlook-COM."""
import os
import sys
from contextlib import nullcontext
from datetime import datetime
from pathlib import Path
from threading import Thread
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from playwright.sync_api import expect, sync_playwright
from python_fake_outlook import FakeFolder, FakeMail, FakeNamespace

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "python-board"))
from browser_board import BoardServer
from outlook_kanban.config import Config
from outlook_kanban.outlook_service import OutlookService
from outlook_kanban.web_outlook import OutlookReader


class Mail(FakeMail):
    def Move(self, target):
        self.Parent._items.remove(self)
        self.EntryID = {"A1": "B2", "B2": "C3"}[self.EntryID]
        target.add(self)
        return self


class Namespace(FakeNamespace):
    def GetDefaultFolder(self, kind):
        return deleted if kind == 3 else super().GetDefaultFolder(kind)

    def GetFolderFromID(self, entry_id, store_id):
        return next(f for f in self.root.Folders if (f.EntryID, f.StoreID) == (entry_id, store_id))


mail = Mail("A1", "Abnahmemail", datetime.now(), "Wichtig")
target, deleted = FakeFolder("Ablage"), FakeFolder("Gelöscht")
ns = Namespace([mail], root_folders=[target, deleted])
for folder, key in [(ns.root, "01"), (ns.inbox, "10"), (ns.sent, "11"), (target, "20"), (deleted, "30")]:
    folder.EntryID, folder.StoreID = key, "AA"


available = True


def service(config):
    if not available:
        raise RuntimeError("Das Testprofil ist nicht erreichbar.")
    obj = OutlookService(config)
    obj._ns, obj._sep = ns, ";"
    return obj


with OutlookReader(Config(), service, nullcontext, writable=True) as reader, BoardServer(reader, port=0) as server:
    Thread(target=server.serve_forever, daemon=True).start()
    try:
        for origin, token in [(server.origin, "invalid"), ("https://example.invalid", server.token)]:
            request = Request(server.origin + "/invoke", data=b"{}", headers={
                "Origin": origin, "Authorization": "Bearer " + token, "Content-Type": "application/json"})
            try:
                urlopen(request, timeout=5)
                raise AssertionError("Ungültige Browser-Sitzung zugelassen")
            except HTTPError as exc:
                assert exc.code == 403
        with sync_playwright() as pw:
            browser = pw.chromium.launch(executable_path=os.environ.get("CHROMIUM"))
            page = browser.new_page()
            page.add_init_script("localStorage.setItem('board.layout.intro','1')")
            page.goto(server.launch_url)
            expect(page.locator(".foot")).to_have_text("Klassisches Outlook · Python-Server")
            card = page.locator(".card").filter(has_text=mail.Subject)
            card.click()
            page.locator('#readerBoard > summary').click()
            page.locator("#folder").select_option("AA-20")
            page.locator('#moveConfirm button[value="cancel"]').click()
            assert mail.Parent is ns.inbox
            page.locator("#folder").select_option("AA-20")
            page.locator("#moveConfirmOk").click()
            expect(page.locator("#undo")).to_be_enabled()
            assert mail.Parent is target and mail.EntryID == "B2"
            page.locator("#loadInbox").click()
            expect(page.locator("#loadInbox")).to_be_enabled()
            page.keyboard.press("Control+z")
            expect(card).to_be_visible()
            assert mail.Parent is ns.inbox and mail.EntryID == "C3" and mail.Categories == "Wichtig"
            available = False
            page.locator("#loadInbox").click()
            expect(page.locator(".foot")).to_have_text("Kein Postfach verbunden")
            expect(page.locator("#message")).to_contain_text("Testprofil")
            expect(page.locator(".card")).to_have_count(0)
            available = True
            page.locator("#loadInbox").click()
            expect(card).to_be_visible()
            browser.close()
    finally:
        server.shutdown()
print("OK – Browserstart, Herkunftsprüfung, Abbruch, Verschieben, Aktualisieren und Strg+Z.")
