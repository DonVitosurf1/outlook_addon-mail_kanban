"""Suchoperatoren und Filter-Chips unter dem Suchfeld im Beispielpostfach prüfen."""
import os
import shutil
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Thread

from playwright.sync_api import expect, sync_playwright


class Quiet(SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass


CHIPS = [("Mit Anhang", "hat:anhang"), ("Älter als 30 Tage", "älter:30"), ("Letzte 7 Tage", "neuer:7"), ("Nur Warten", "status:Warten")]


def check(page, base):
    page.goto(base)
    page.locator('#moreTools summary').click()
    page.locator('#backDemo').click()
    expect(page.locator('.card').first).to_be_visible()
    search = page.locator('#search')
    chips = page.locator('#searchChips')
    assert 'von:' in (search.get_attribute('placeholder') or '')
    expect(chips).to_be_hidden()
    search.fill('a')
    expect(chips).to_be_visible()
    for label, _ in CHIPS:
        expect(chips.get_by_role('button', name=label)).to_have_attribute('aria-pressed', 'false')
    before = page.locator('.card').count()
    attachment = chips.get_by_role('button', name='Mit Anhang')
    attachment.click()
    expect(search).to_have_value('a hat:anhang')
    expect(attachment).to_have_attribute('aria-pressed', 'true')
    expect(search).to_be_focused()
    assert page.locator('.card').count() <= before
    attachment.click()
    expect(search).to_have_value('a')
    expect(attachment).to_have_attribute('aria-pressed', 'false')
    # Getippte Operatoren schalten den passenden Chip ebenfalls an.
    search.fill('a status:warten')
    expect(chips.get_by_role('button', name='Nur Warten')).to_have_attribute('aria-pressed', 'true')
    search.fill('')
    expect(chips).to_be_hidden()


if __name__ == "__main__":
    dist = Path(__file__).resolve().parents[1] / "dist"
    with ThreadingHTTPServer(("127.0.0.1", 0), partial(Quiet, directory=dist)) as server:
        Thread(target=server.serve_forever, daemon=True).start()
        try:
            with sync_playwright() as pw:
                browser = pw.chromium.launch(executable_path=os.getenv("CHROMIUM") or shutil.which("chromium"))
                page = browser.new_page(viewport={"width": 1280, "height": 720})
                page.add_init_script("localStorage.setItem('board.layout.intro','1')")
                errors = []
                page.on("pageerror", lambda error: errors.append(str(error)))
                check(page, f"http://127.0.0.1:{server.server_port}")
                assert not errors, errors
                print("OK – Suchoperatoren und Filter-Chips")
                browser.close()
        finally:
            server.shutdown()
