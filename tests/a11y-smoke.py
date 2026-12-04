"""Barrierefreiheit: axe-core prüft Board, Dialoge und Ansichten in Hell, Dunkel und schmalem Fenster.

Voraussetzung: `npm run build` und `npm install` (axe-core liegt in node_modules).
Ernste und kritische Verstöße lassen den Test fehlschlagen. Mittlere und geringe werden nur gemeldet.
"""
import json
import os
import shutil
import sys
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Thread

from playwright.sync_api import expect, sync_playwright

ROOT = Path(__file__).resolve().parents[1]
AXE = ROOT / "node_modules" / "axe-core" / "axe.min.js"
BLOCKING = {"serious", "critical"}
RULES = {"runOnly": {"type": "tag", "values": ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "best-practice"]}}


class Quiet(SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass


def audit(page, label, blocking, notes):
    """Führt axe aus und sortiert die Verstöße nach Gewicht."""
    result = page.evaluate("(rules) => axe.run(document, rules)", RULES)
    for violation in result["violations"]:
        targets = [node["target"][-1] for node in violation["nodes"][:3]]
        detail = (violation["nodes"][0]["any"] or violation["nodes"][0]["all"] or [{"message": ""}])[0]["message"]
        entry = f"{label}: {violation['id']} ({violation['impact']}) {violation['help']} → {', '.join(targets)} [{detail}]"
        (blocking if violation["impact"] in BLOCKING else notes).append(entry)


def walk(page, label, blocking, notes):
    page.locator("#moreTools summary").click()
    page.locator("#backDemo").click()
    expect(page.locator(".card").first).to_be_visible()
    page.keyboard.press("Escape")
    audit(page, f"{label} · Board", blocking, notes)

    page.locator(".card").first.click()
    expect(page.locator("#detail")).to_be_visible()
    audit(page, f"{label} · Maildialog", blocking, notes)
    page.keyboard.press("Escape")

    page.locator("#cockpit-start").evaluate("(b) => b.click()")
    expect(page.locator("#cockpit-dialog")).to_be_visible()
    audit(page, f"{label} · Start und Übersicht", blocking, notes)
    page.keyboard.press("Escape")

    for tab, name in [("calendar", "Kalender"), ("cases", "Vorgänge"), ("routines", "Routinen")]:
        page.locator(f"#tab-{tab}").click()
        audit(page, f"{label} · {name}", blocking, notes)
    page.locator("#tab-board").click()

    page.keyboard.press("Control+t")
    expect(page.get_by_role("region", name="Morgen-Triage")).to_be_visible()
    audit(page, f"{label} · Morgen-Triage", blocking, notes)


if __name__ == "__main__":
    if not AXE.exists():
        sys.exit("axe-core fehlt: im Projekt `npm install` ausführen.")
    dist = ROOT / "dist"
    blocking, notes = [], []
    with ThreadingHTTPServer(("127.0.0.1", 0), partial(Quiet, directory=dist)) as server:
        Thread(target=server.serve_forever, daemon=True).start()
        try:
            with sync_playwright() as pw:
                browser = pw.chromium.launch(executable_path=os.getenv("CHROMIUM") or shutil.which("chromium"))
                for scheme, width, height in [("light", 1280, 800), ("dark", 1280, 800), ("light", 680, 800)]:
                    page = browser.new_page(viewport={"width": width, "height": height}, color_scheme=scheme)
                    page.add_init_script("localStorage.setItem('board.layout.intro','1')")
                    page.goto(f"http://127.0.0.1:{server.server_port}")
                    page.add_script_tag(path=str(AXE))
                    walk(page, f"{scheme} {width}px", blocking, notes)
                    page.close()
                browser.close()
        finally:
            server.shutdown()
    for line in notes:
        print("HINWEIS", line)
    if blocking:
        for line in blocking:
            print("FEHLER ", line)
        sys.exit(f"{len(blocking)} ernste Verstöße gegen die Barrierefreiheit")
    print(f"OK – keine ernsten Verstöße (axe, {len(notes)} Hinweise)")
