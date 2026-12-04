"""Darstellung: Hell/Dunkel/Wie System, Speicherung und Befehlspalette."""
import os
import shutil
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Thread

from playwright.sync_api import expect, sync_playwright

DIST = Path(__file__).resolve().parents[1] / "dist"


class Quiet(SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass


def page_bg(page):
    return page.evaluate("getComputedStyle(document.body).backgroundColor")


def open_nav(page):
    toggle = page.locator("#navToggle")
    if toggle.is_visible() and toggle.get_attribute("aria-expanded") != "true":
        toggle.click()


if __name__ == "__main__":
    with ThreadingHTTPServer(("127.0.0.1", 0), partial(Quiet, directory=DIST)) as server:
        Thread(target=server.serve_forever, daemon=True).start()
        try:
            with sync_playwright() as pw:
                browser = pw.chromium.launch(executable_path=os.getenv("CHROMIUM") or shutil.which("chromium"))
                for os_scheme, other in [("light", "dark"), ("dark", "light")]:
                    context = browser.new_context(color_scheme=os_scheme, viewport={"width": 1280, "height": 800})
                    page = context.new_page()
                    page.add_init_script("if(!sessionStorage.seen){sessionStorage.seen=1;localStorage.setItem('board.layout.intro','1')}")
                    page.goto(f"http://127.0.0.1:{server.server_port}")
                    open_nav(page)
                    select = page.locator("#themeSelect")
                    expect(select).to_have_value("system")
                    system_bg = page_bg(page)
                    select.select_option(other)
                    assert page.evaluate("document.documentElement.dataset.theme") == other
                    assert page_bg(page) != system_bg, "Schalter ändert die Farben nicht"
                    page.reload()
                    open_nav(page)
                    expect(page.locator("#themeSelect")).to_have_value(other)
                    assert page.evaluate("document.documentElement.dataset.theme") == other
                    page.locator("#themeSelect").select_option("system")
                    assert page.evaluate("document.documentElement.dataset.theme") is None
                    assert page_bg(page) == system_bg
                    context.close()
                browser.close()
        finally:
            server.shutdown()
    print("OK – Darstellung folgt dem System, lässt sich umschalten und bleibt nach dem Neuladen erhalten")
