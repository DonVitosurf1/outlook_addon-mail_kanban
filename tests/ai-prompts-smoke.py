"""Lokale KI: Das Python-Board sendet für feste Eingaben genau die Anfragen aus tests/fixtures/ai-requests.json.

Dieselbe Datei prüft der Rust-Test `requests_match_the_shared_fixture` (src-tauri/ollama/tests/local_http.rs).
So bleiben Desktop-App und Browserboard gleich. Nach einer gewollten Änderung an ai_prompts.json:
    python tests/ai-prompts-smoke.py --update
schreibt die erwarteten Anfragen neu; danach muss auch der Rust-Test wieder bestehen.
"""
import json
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "python-board"))

from outlook_kanban import web_ai_chat, web_ai_local, web_ai_prompts  # noqa: E402

FIXTURE = ROOT / "tests" / "fixtures" / "ai-requests.json"
COMPARED = ("keep_alive", "format", "options", "think", "messages")


def run(case: dict, metadata: dict) -> dict:
    """Execute one command against a recording fake server and return the /api/chat payload."""
    sent = []

    def fake(self, path, body=None):
        sent.append((path, body))
        if path == "/api/show":
            return metadata
        if path == "/api/chat":
            return {"message": {"content": json.dumps(case["antwort"], ensure_ascii=False)}, "prompt_eval_count": 10}
        raise AssertionError("Unerwarteter Endpunkt " + path)

    original = web_ai_local.LocalModel._request
    web_ai_local.LocalModel._request = fake
    web_ai_local.forget_verified()
    try:
        web_ai_chat.execute("ai_" + case["befehl"], {"url": "http://127.0.0.1:11434", "model": "lokal", **case["args"]})
    finally:
        web_ai_local.LocalModel._request = original
    paths = [path for path, _ in sent]
    assert paths == ["/api/show", "/api/chat"], paths
    return sent[1][1]


def main() -> None:
    fixture = json.loads(FIXTURE.read_text(encoding="utf-8"))
    update = "--update" in sys.argv
    manual = next(c for c in fixture["faelle"] if c["befehl"] == "reply")
    order = {**manual, "args": {**manual["args"], "instruction": "Donnerstag anbieten"}}
    payload = run(order, fixture["metadata"])
    assert json.loads(payload["messages"][1]["content"]).get("schreibauftrag") == "Donnerstag anbieten"
    for case in fixture["faelle"]:
        payload = run(case, fixture["metadata"])
        actual = {key: payload[key] for key in COMPARED if key in payload}
        if update:
            case["anfrage"] = actual
            continue
        expected = case["anfrage"]
        for key in COMPARED:
            got, want = web_ai_prompts.dumps(actual.get(key)), web_ai_prompts.dumps(expected.get(key))
            assert got == want, f"{case['befehl']}.{key}:\n  gesendet {got}\n  erwartet {want}"
    if update:
        FIXTURE.write_text(json.dumps(fixture, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
        print("Aktualisiert:", FIXTURE)
        return

    # Feste Eigenschaften, unabhängig von den Prompttexten.
    analyze = next(c for c in fixture["faelle"] if c["befehl"] == "analyze")["anfrage"]
    assert list(analyze["format"]["properties"])[0] == "zusammenfassung"
    user = json.loads(analyze["messages"][1]["content"])
    assert user["eingang_wochentag"] == "Freitag" and user["artenliste"] == ["Rechnung", "Anfrage"]
    assert [f["ordner"] for f in user["ordnerliste"]] == ["/Labor"], "Archivordner mit _ bleiben draußen"
    assert analyze["think"] is False and analyze["options"]["num_ctx"] == 8192
    choose = next(c for c in fixture["faelle"] if c["befehl"] == "choose")["anfrage"]
    assert list(choose["format"]["properties"]) == ["grund", "ordner"]
    assert choose["format"]["properties"]["ordner"]["enum"] == ["/Labor", "/Einkauf", None]
    reply = next(c for c in fixture["faelle"] if c["befehl"] == "reply")["anfrage"]
    assert reply["options"]["temperature"] == 0.3 and "think" not in reply
    assert "verlauf" in json.loads(reply["messages"][1]["content"])
    profile = next(c for c in fixture["faelle"] if c["befehl"] == "profile")["anfrage"]
    assert profile["format"]["required"] == ["zweck", "stichworte", "passt", "nicht"]

    # Füllt der Prompt das Kontextfenster, meldet das Board einen Fehler statt einer abgeschnittenen Analyse.
    case = dict(next(c for c in fixture["faelle"] if c["befehl"] == "cluster_name"))
    original = web_ai_local.LocalModel._request

    def overflow(self, path, body=None):
        if path == "/api/show":
            return fixture["metadata"]
        return {"message": {"content": "{\"name\":\"X\"}"}, "prompt_eval_count": body["options"]["num_ctx"]}

    web_ai_local.LocalModel._request = overflow
    web_ai_local.forget_verified()
    try:
        web_ai_chat.execute("ai_cluster_name", {"url": "http://127.0.0.1:11434", "model": "lokal", **case["args"]})
    except web_ai_local.LocalModelError as error:
        assert "Kontextfenster" in str(error), error
    else:
        raise AssertionError("Überlauf des Kontextfensters wurde nicht gemeldet")
    finally:
        web_ai_local.LocalModel._request = original

    # Ein Lokalitätsnachweis gilt für weitere Befehle, ohne erneut /api/show abzufragen.
    calls = []

    def counting(self, path, body=None):
        calls.append(path)
        if path == "/api/show":
            return fixture["metadata"]
        return {"message": {"content": "{\"name\":\"Hotel\"}"}}

    web_ai_local.LocalModel._request = counting
    web_ai_local.forget_verified()
    try:
        for _ in range(3):
            web_ai_chat.execute("ai_cluster_name", {"url": "http://127.0.0.1:11434", "model": "lokal", **case["args"]})
    finally:
        web_ai_local.LocalModel._request = original
        web_ai_local.forget_verified()
    assert calls == ["/api/show", "/api/chat", "/api/chat", "/api/chat"], calls
    streaming(fixture)
    print("OK · Python-Board sendet dieselben KI-Anfragen wie die Desktop-App (", len(fixture["faelle"]), "Befehle ) und streamt Antwortentwürfe")


def partial_answers() -> None:
    partial = web_ai_local.partial_answer
    assert partial("") == "" and partial('{"antwort":') == ""
    assert partial('{"antwort" : "Guten Ta') == "Guten Ta"
    assert partial(r'{"antwort":"Zeile\nzwei \"x\" \u00e4\ud83d\ude00 ok"}') == 'Zeile\nzwei "x" ä\U0001F600 ok'
    assert partial(r'{"antwort":"a\u00') == "a" and partial('{"antwort":"a\\') == "a"


def serve(routes: dict):
    """Lokaler Testserver: ``routes`` bildet Pfad auf (Status, Antwortzeilen) ab; merkt sich die Anfragen."""
    seen = []

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def answer(self, body=None):
            seen.append((self.path, body))
            status, lines = routes.get(self.path, (404, ['{"error":{"code":404,"message":"File Not Found"}}']))
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            for line in lines:
                self.wfile.write((line + "\n").encode("utf-8"))
                self.wfile.flush()
                time.sleep(0.01)

        def do_GET(self):
            self.answer()

        def do_POST(self):
            self.answer(json.loads(self.rfile.read(int(self.headers["Content-Length"]))))

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server, seen


def draft(port: int) -> tuple[list[str], dict]:
    """Startet ai_reply_start und fragt wie das Board ai_reply_poll ab, bis der Entwurf fertig ist."""
    args = {"url": f"http://127.0.0.1:{port}", "model": "lokal", "profile": "",
            "mail": {"sender": "a@example.org", "subject": "Termin", "body": "Passt Freitag?"}}
    job = web_ai_chat.execute("ai_reply_start", args)
    assert isinstance(job, str) and job.startswith("entwurf-"), job
    texts, until = [], time.monotonic() + 10
    while time.monotonic() < until:
        progress = web_ai_chat.execute("ai_reply_poll", {"job": job})
        if progress["done"]:
            try:
                web_ai_chat.execute("ai_reply_poll", {"job": job})
            except web_ai_local.LocalModelError as error:
                assert "Unbekannter Antwortentwurf" in str(error)
            else:
                raise AssertionError("Abgeholter Entwurf bleibt gespeichert")
            return texts, progress
        if progress["text"] and (not texts or texts[-1] != progress["text"]):
            texts.append(progress["text"])
        time.sleep(0.005)
    raise AssertionError("Entwurf wurde nicht fertig")


def streaming(fixture: dict) -> None:
    """Gestreamter Antwortentwurf (ai_reply_start/ai_reply_poll) wie in der Desktop-App."""
    partial_answers()
    pieces = ['{"antwort":"Guten', r' Tag,\n', 'Freitag passt.', '"}']
    ollama = [json.dumps({"message": {"content": piece}, "done": False}) for piece in pieces]
    ollama.append(json.dumps({"message": {"content": ""}, "done": True, "prompt_eval_count": 50}))
    server, seen = serve({"/api/show": (200, [json.dumps(fixture["metadata"])]), "/api/chat": (200, ollama)})
    web_ai_local.forget_verified()
    try:
        texts, progress = draft(server.server_address[1])
    finally:
        server.shutdown()
    assert progress == {"text": "Guten Tag,\nFreitag passt.", "done": True, "error": None}, progress
    assert texts and texts[0] == "Guten" and all(t.startswith("Guten") for t in texts), texts
    chat = next(body for path, body in seen if path == "/api/chat")
    assert chat["stream"] is True and chat["options"]["temperature"] == 0.3

    # llama.cpp liefert SSE-Zeilen in OpenAI-Form.
    sse = ["data: " + json.dumps({"choices": [{"delta": {"content": piece}, "finish_reason": None}]}) for piece in pieces]
    sse += ["data: " + json.dumps({"choices": [{"delta": {}, "finish_reason": "stop"}]}), "data: [DONE]"]
    props = {"model_path": "C:/m/lokal.gguf", "default_generation_settings": {"n_ctx": 8192}}
    server, seen = serve({"/props": (200, [json.dumps(props)]), "/v1/models": (200, ['{"data":[{"id":"lokal"}]}']),
                          "/v1/chat/completions": (200, sse)})
    web_ai_local.forget_verified()
    try:
        texts, progress = draft(server.server_address[1])
    finally:
        server.shutdown()
    assert progress["text"] == "Guten Tag,\nFreitag passt." and progress["error"] is None, progress
    body = next(body for path, body in seen if path == "/v1/chat/completions")
    assert body["stream"] is True and body["temperature"] == 0.3, body

    # Bricht der Strom ohne Abschluss ab, meldet der Entwurf einen Fehler statt halben Text.
    server, _ = serve({"/api/show": (200, [json.dumps(fixture["metadata"])]), "/api/chat": (200, ollama[:2])})
    web_ai_local.forget_verified()
    try:
        _, progress = draft(server.server_address[1])
    finally:
        server.shutdown()
        web_ai_local.forget_verified()
    assert progress["done"] and "unvollständig" in (progress["error"] or ""), progress


if __name__ == "__main__":
    main()
