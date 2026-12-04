"""„Was ist neu“: kein Hinweis beim ersten Start, einmal nach einem Update, jederzeit über die Befehlspalette."""
import json
import os
import shutil
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Thread

from playwright.sync_api import expect, sync_playwright

ROOT = Path(__file__).resolve().parents[1]
VERSION = json.loads((ROOT / "package.json").read_text(encoding="utf-8"))["version"]


class Quiet(SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass


def open_demo(page):
    page.locator('#moreTools summary').click()
    page.locator('#backDemo').click()
    expect(page.locator('.card').first).to_be_visible()


def check_first_start(browser, base):
    page = browser.new_page()
    page.add_init_script("localStorage.setItem('board.layout.intro','1')")
    page.goto(base)
    open_demo(page)
    expect(page.locator('#whatsNewDialog')).not_to_be_visible()
    assert page.evaluate("localStorage.getItem('outlook-kanban-seen-version')") == VERSION


def check_after_update(browser, base):
    page = browser.new_page()
    page.goto(base)
    page.evaluate("localStorage.setItem('board.layout.intro','1');localStorage.setItem('outlook-kanban-seen-version','0.2.2')")
    page.reload()
    dialog = page.locator('#whatsNewDialog')
    expect(dialog).to_be_visible()
    expect(dialog.get_by_role('heading')).to_have_text(f'Neu in {VERSION}')
    assert dialog.locator('li').count() > 0
    dialog.get_by_role('button', name='Verstanden').click()
    expect(dialog).not_to_be_visible()
    page.reload()
    expect(page.locator('#searchChips')).to_be_attached()
    expect(dialog).not_to_be_visible()
    page.keyboard.press('Control+k')
    page.locator('#paletteFilter').fill('Was ist neu')
    page.keyboard.press('Enter')
    expect(dialog).to_be_visible()


if __name__ == "__main__":
    with ThreadingHTTPServer(("127.0.0.1", 0), partial(Quiet, directory=ROOT / "dist")) as server:
        Thread(target=server.serve_forever, daemon=True).start()
        try:
            with sync_playwright() as pw:
                browser = pw.chromium.launch(executable_path=os.getenv("CHROMIUM") or shutil.which("chromium"))
                base = f"http://127.0.0.1:{server.server_port}"
                check_first_start(browser, base)
                check_after_update(browser, base)
                print("OK – Was ist neu")
                browser.close()
        finally:
            server.shutdown()
