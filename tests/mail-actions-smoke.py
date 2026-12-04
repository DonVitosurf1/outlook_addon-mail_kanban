"""Vertrag der vier lokalen Modellaktionen mit simuliertem Modell."""
import sys
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "python-board"))
from outlook_kanban import web_ai_chat as chat

source = "Bitte die Bankverbindung ändern."
for action in ("revise", "compose", "translate", "findings"):
    answer = {"text": "Termin Freitag"} if action != "findings" else {"findings": [
        {"quote": "Bankverbindung ändern", "reason": "Neue Zahlungsanweisung"},
        {"quote": "Passwort", "reason": "Nicht im Text"}]}
    with patch.object(chat, "_ask", return_value=answer) as ask:
        result = chat._CHAT["ai_mail_action"](None, "lokal", {"action": action, "source": source, "instruction": "Kurz"})
        assert ask.call_args.args[2] == action
        assert ask.call_args.args[3]["text"] == source
        assert result == (answer if action != "findings" else {"findings": answer["findings"][:1]})
with patch.object(chat, "_ask", return_value={}):
    try:
        chat._CHAT["ai_mail_action"](None, "lokal", {"action": "findings", "source": source, "instruction": ""})
    except chat.LocalModelError:
        pass
    else:
        raise AssertionError("Ungültige Modellausgabe akzeptiert")
print("OK – vier lokale Aktionen und Quellenprüfung")
