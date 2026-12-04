"""Windows: Das ausgelieferte CMD aus einem entpackten ZIP mit echtem Chrome starten."""
import os
import subprocess
import sys
import time
import zipfile
from pathlib import Path
from tempfile import TemporaryDirectory

from playwright.sync_api import expect, sync_playwright

root = Path(__file__).resolve().parents[1]
with TemporaryDirectory(prefix="Mail Board CMD ", ignore_cleanup_errors=True) as directory:
    package = Path(directory)
    with zipfile.ZipFile(root / "downloads/Mail-Board-Python.zip") as archive:
        assert not any(name.lower().endswith(".exe") for name in archive.namelist())
        assert archive.testzip() is None
        archive.extractall(package)
    # Der Test startet denselben Browser ohne sichtbares Fenster. Der Prüfport ist
    # kurzlebig und wird ausschließlich vom Teststarter angefordert.
    launcher = package / "headless.cmd"
    launcher.write_bytes(b'@echo off\r\n"%CHROMIUM%" --headless=new --remote-debugging-port=0 %*\r\n')
    env = dict(os.environ, MAILBOARD_PYTHON=sys.executable, MAILBOARD_BROWSER=str(launcher))
    with (package / "startup.log").open("wb") as log:
        proc = subprocess.Popen(["cmd.exe", "/d", "/c", r".\Mail-Board.cmd", "demo"], cwd=package,
                                env=env, stdout=log, stderr=log)
        try:
            port_file = package / ".mail-board/browser/DevToolsActivePort"
            deadline = time.monotonic() + 40
            while not port_file.exists():
                if proc.poll() is not None:
                    import re
                    message = (package / "startup.log").read_text("utf-8", errors="replace")
                    raise RuntimeError(re.sub(r"#[\w-]+", "#…", message))
                if time.monotonic() > deadline:
                    raise TimeoutError("Browserstart aus dem ZIP fehlgeschlagen")
                time.sleep(0.2)
            port = int(port_file.read_text().splitlines()[0])
            with sync_playwright() as pw:
                browser = pw.chromium.connect_over_cdp(f"http://127.0.0.1:{port}")
                page = browser.contexts[0].pages[0]
                expect(page.locator(".foot")).to_have_text("Beispielpostfach")
                expect(page.locator(".card")).to_have_count(14)
                assert page.evaluate("!window.__TAURI__")
                page.reload()
                expect(page.locator(".card")).to_have_count(14)
                browser.new_browser_cdp_session().send("Browser.close")
        finally:
            if proc.poll() is None:
                subprocess.run(["taskkill", "/pid", str(proc.pid), "/t", "/f"], capture_output=True)
            proc.wait(timeout=10)
print("OK – entpacktes Python-ZIP, echter CMD-Start, Browserprofil und 14 Demokarten.")
