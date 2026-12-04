"""Prüft den Outlook-Hintergrundserver über die echte stdin/stdout-Pipe (Demo-Quelle).

Testet Protokoll, Fehlerverhalten und die Datenformate, ohne Outlook. Die COM-Quelle
selbst lässt sich nur unter Windows mit klassischem Outlook prüfen.
"""
import json
import subprocess
import sys
from pathlib import Path

SERVER = Path(__file__).resolve().parents[1] / "outlook-server" / "mailboard_server.py"

FOLDER_KEYS = {"id", "name", "path", "isInbox", "parentId", "rootId", "omitted"}
CARD_KEYS = {"id", "storeId", "folderId", "folder", "subject", "sender", "senderEmail",
             "received", "conversationId", "body", "status", "hasStatus", "tags",
             "attachments", "isSent", "recipients", "recipientEmails", "statusSince",
             "followUp", "snoozeUntil", "note"}


def main():
    # Ohne Site-Packages fehlt pywin32 auch auf Rechnern mit eingerichtetem Outlook.
    live = subprocess.run([sys.executable, "-I", "-S", str(SERVER)],
                          input='{"id":1,"args":["--inbox"]}\n', capture_output=True,
                          text=True, encoding="utf-8", timeout=10)
    assert live.returncode != 0 and not live.stdout, "Live-Start hat Beispieldaten geliefert"
    assert "Outlook" in live.stderr, live.stderr
    import importlib.util
    from unittest.mock import Mock
    spec = importlib.util.spec_from_file_location("board_server", SERVER)
    server = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(server)
    backend = server.OutlookBackend.__new__(server.OutlookBackend)
    backend._ns = Mock()
    backend._store = "1234"
    mail = backend._ns.GetItemFromID.return_value
    mail.Parent.EntryID, mail.Parent.StoreID = "01", "1234"
    mail.Class, mail.MessageClass, mail.Body = 43, "IPM.Note", "A" * 1700
    assert json.loads(server.handle(backend, ["--body", "AB01", "01"]))["text"] == mail.Body
    backend._ns.Application.CreateItem.return_value.GetInspector.WordEditor.Content.Text = ""
    server.handle(backend, ["--compose", "anna@example.test", "Test", "Termin Freitag"])
    draft = backend._ns.Application.CreateItem.return_value
    draft.GetInspector.WordEditor.Range.return_value.InsertBefore.assert_called_once_with("Termin Freitag")
    draft.Display.assert_called_once_with(False)
    check_unavailable_profile()
    proc = subprocess.Popen(
        [sys.executable, str(SERVER), "--demo"],
        stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
        text=True, encoding="utf-8", bufsize=1,
    )
    try:
        checks(proc)
    finally:
        proc.stdin.close()
        proc.wait(timeout=5)
    print("OK – Protokoll, Ordner, Karten und Fehlerfälle des Hintergrundservers.")


def check_unavailable_profile():
    # COM-Module sind vorhanden, aber das Outlook-Profil lässt sich nicht öffnen.
    bootstrap = """
import runpy, sys
from unittest.mock import Mock
sys.modules['pythoncom'] = Mock()
win32com = Mock()
win32com.client.Dispatch.side_effect = RuntimeError('Testprofil nicht verfügbar')
sys.modules['win32com'] = win32com
sys.modules['win32com.client'] = win32com.client
runpy.run_path(sys.argv[1], run_name='__main__')
"""
    commands = ["--source", "--folders", "--source"]
    requests = "".join(json.dumps({"id": i, "args": [cmd]}) + "\n" for i, cmd in enumerate(commands))
    result = subprocess.run([sys.executable, "-I", "-S", "-c", bootstrap, str(SERVER)],
                            input=requests, capture_output=True, text=True, encoding="utf-8",
                            timeout=10, check=True)
    before, folders, after = map(json.loads, result.stdout.splitlines())
    assert json.loads(ok_out(before)) == json.loads(ok_out(after)) == "outlook"
    assert not folders["ok"] and "Testprofil" in folders["err"], folders


def call(proc, req_id, args):
    proc.stdin.write(json.dumps({"id": req_id, "args": args}) + "\n")
    proc.stdin.flush()
    line = proc.stdout.readline()
    assert line, "Keine Antwort vom Server erhalten"
    return json.loads(line)


def checks(proc):
    # Bereitschaft/Ping
    pong = call(proc, 1, ["--ping"])
    assert pong == {"id": 1, "ok": True, "out": json.dumps("pong"), "err": None}, pong

    # Antwort trägt die Anfrage-ID zurück (Zuordnung bei paralleler Nutzung)
    assert call(proc, 7, ["--ping"])["id"] == 7
    assert json.loads(ok_out(call(proc, 10, ["--source"]))) == "demo"

    # Ordner: richtige Form, genau ein Posteingang
    folders = json.loads(ok_out(call(proc, 2, ["--folders"])))
    assert isinstance(folders, list) and folders, "Ordnerliste leer"
    for f in folders:
        assert FOLDER_KEYS <= set(f), f"Ordner-Felder fehlen: {FOLDER_KEYS - set(f)}"
    assert sum(1 for f in folders if f["isInbox"]) == 1, "genau ein Posteingang erwartet"

    # Posteingang: nur Posteingangs-Karten, vollständige Form
    inbox = json.loads(ok_out(call(proc, 3, ["--inbox"])))
    assert inbox, "Posteingang leer"
    for c in inbox:
        assert CARD_KEYS <= set(c), f"Karten-Felder fehlen: {CARD_KEYS - set(c)}"
        assert c["folderId"] == "INBOX"
        assert isinstance(c["tags"], list) and isinstance(c["attachments"], list)

    # Board: Posteingang plus ausgewählter Ordner
    board = json.loads(ok_out(call(proc, 4, ["--board", json.dumps(["F-PROJ"])])))
    folder_ids = {c["folderId"] for c in board}
    assert "INBOX" in folder_ids and "F-PROJ" in folder_ids, folder_ids
    assert "F-TIPS" not in folder_ids, "nicht gewählter Ordner darf nicht erscheinen"

    # Einzelner Ordner
    one = json.loads(ok_out(call(proc, 5, ["--folder", "F-PROJ"])))
    assert one and all(c["folderId"] == "F-PROJ" for c in one)
    first = json.loads(ok_out(call(proc, 11, ["--folder-page", "INBOX", "1"])))
    assert [row["id"] for row in first["cards"]] == ["DEMO-1"] and first["next"]
    last = json.loads(ok_out(call(proc, 12, ["--folder-page", "INBOX", "1", first["next"]])))
    assert [row["id"] for row in last["cards"]] == ["DEMO-2"] and last["next"] is None

    # Nicht portierter Befehl: klarer Fehler, Server läuft weiter
    bad = call(proc, 6, ["--draft", "x", "y", "reply", "Text"])
    assert bad["ok"] is False and "noch nicht portiert" in bad["err"], bad
    assert call(proc, 8, ["--ping"])["ok"] is True, "Server nach Fehler nicht mehr ansprechbar"

    # Ungültige Anfrage ohne Befehl
    empty = call(proc, 9, [])
    assert empty["ok"] is False, empty


def ok_out(reply):
    assert reply["ok"] is True, f"Befehl fehlgeschlagen: {reply.get('err')}"
    return reply["out"]


if __name__ == "__main__":
    main()
