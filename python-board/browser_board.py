"""Lokaler Browserhost für die Mail-Board-Oberfläche und den Outlook-COM-Worker."""
import argparse
import hmac
import json
import os
import secrets
import site
import socket
import subprocess
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Lock

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / ".mail-board"
DEPS = DATA / f"python-{sys.implementation.cache_tag}-{64 if sys.maxsize > 2**32 else 32}"
ASSETS = {"/": ("index.html", "text/html"), "/board.js": ("board.js", "text/javascript"),
          "/board.css": ("board.css", "text/css"), "/host.js": ("host.js", "text/javascript")}


class BoardServer(ThreadingHTTPServer):
    allow_reuse_address = False

    def server_bind(self):
        if hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
            self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        super().server_bind()

    def __init__(self, reader, port=41963):
        super().__init__(("127.0.0.1", port), Handler)
        self.origin = f"http://127.0.0.1:{self.server_port}"
        self.reader = reader
        self.token = secrets.token_urlsafe(32)
        self.launch_url = self.origin + "/#" + self.token
        self.page = None
        self.lock = Lock()

    def invoke(self, route, payload):
        if self.reader is None:
            raise ValueError("Im Beispielpostfach ist der Outlook-Zugriff deaktiviert.")
        with self.lock:
            if route == "/session":
                self.reader.reset_batch()
                self.page = secrets.token_urlsafe(24)
                return self.page
            if self.page is None or payload.get("page") != self.page:
                raise ValueError("Das Board wurde erneut geöffnet. Bitte die Seite neu laden.")
            command, args = payload.get("command"), payload.get("args")
            if not isinstance(command, str) or not isinstance(args, dict):
                raise ValueError("Ungültiger Board-Befehl.")
            if command == "outlook_test_window":
                raise ValueError("Das separate EXE-Testfenster ist im Browserbetrieb deaktiviert.")
            result = self.reader.read(command, args)
            if args.get("withSource") and command in {"outlook_board", "outlook_folder", "outlook_folder_page", "outlook_backlog"}:
                result = {"source": "python", "rows": result}
            return result if command.startswith("ai_") else json.dumps(result, ensure_ascii=False)


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *_):
        pass

    def valid_host(self):
        return self.headers.get("Host") == self.server.origin.removeprefix("http://")

    def reply(self, body, mime, status=200):
        self.send_response(status)
        self.send_header("Content-Type", mime + "; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Content-Security-Policy", "default-src 'self'; connect-src 'self'; "
                         "style-src 'self' 'unsafe-inline'; img-src 'self' data:; "
                         "frame-ancestors 'none'; base-uri 'none'; form-action 'none'")
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if not self.valid_host():
            return self.send_error(403)
        if self.path not in ASSETS:
            return self.send_error(404)
        name, mime = ASSETS[self.path]
        path = (Path(__file__).parent if name == "host.js" else ROOT / "dist") / name
        body = path.read_bytes()
        if self.path == "/":
            mode = "live" if self.server.reader is not None else "demo"
            body = body.replace(b'<script src="board.js"', (
                f'<script src="host.js" data-mode="{mode}"></script><script src="board.js"').encode())
        self.reply(body, mime)

    def do_POST(self):
        if (not self.valid_host() or self.headers.get("Origin") != self.server.origin or
                not hmac.compare_digest(self.headers.get("Authorization", "").encode(),
                                        ("Bearer " + self.server.token).encode())):
            return self.send_error(403)
        if self.path not in {"/invoke", "/session"}:
            return self.send_error(404)
        if self.headers.get_content_type() != "application/json":
            return self.send_error(415)
        try:
            length = int(self.headers.get("Content-Length", "0"))
            if not 0 < length <= 8_000_000:
                return self.send_error(413)
            payload = json.loads(self.rfile.read(length))
            if not isinstance(payload, dict):
                return self.send_error(400)
            result = {"value": self.server.invoke(self.path, payload)}
        except Exception as exc:
            result = {"error": str(exc)}
        self.reply(json.dumps(result).encode(), "application/json")


def browser_path():
    if path := os.environ.get("MAILBOARD_BROWSER"):
        candidates = [Path(path)]
    else:
        candidates = []
        if portable := os.environ.get("USB_PORTABLE_APPS"):
            candidates.append(Path(portable) / "GoogleChromePortable/App/Chrome-bin/chrome.exe")
        for key in ("ProgramFiles(x86)", "ProgramFiles"):
            if base := os.environ.get(key):
                candidates.extend(Path(base) / rel for rel in
                                  ("Microsoft/Edge/Application/msedge.exe", "Google/Chrome/Application/chrome.exe"))
    for path in candidates:
        if path.is_file():
            return path
    raise ValueError("Edge oder Chrome fehlt. MAILBOARD_BROWSER auf die Browserdatei setzen.")


def run():
    parser = argparse.ArgumentParser()
    parser.add_argument("mode", choices=("live", "demo", "einrichten"), nargs="?", default="live")
    args = parser.parse_args()
    if args.mode == "einrichten":
        return subprocess.call([sys.executable, "-B", "-m", "pip", "--isolated", "install",
                                "--disable-pip-version-check", "--no-cache-dir", "--target", str(DEPS),
                                "--upgrade", "pywin32>=306"])
    if DEPS.is_dir():
        site.addsitedir(str(DEPS))
    for name in ("index.html", "board.js", "board.css"):
        if not (ROOT / "dist" / name).is_file():
            raise ValueError("Board-Dateien fehlen. ZIP vollständig entpacken oder npm run build ausführen.")
    from contextlib import nullcontext
    from outlook_kanban.config import Config
    from outlook_kanban.web_outlook import OutlookReader

    browser = browser_path()
    reader = OutlookReader(Config(), writable=True, cache_path=DATA / "embeddings") if args.mode == "live" else nullcontext()
    with reader as backend, BoardServer(backend) as server:
        subprocess.Popen([str(browser), f"--user-data-dir={DATA / 'browser'}", "--no-first-run",
                          "--no-default-browser-check", f"--app={server.launch_url}"])
        print("Mail-Board läuft. Zum Beenden in diesem Fenster Strg+C drücken.", flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
    return 0


if __name__ == "__main__":
    try:
        sys.exit(run())
    except (OSError, ValueError, ImportError) as error:
        sys.exit(f"Mail-Board konnte nicht starten: {error}")
