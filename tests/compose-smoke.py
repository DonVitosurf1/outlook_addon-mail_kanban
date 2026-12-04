"""outlook_compose öffnet eine neue Mail am simulierten Outlook, ohne COM."""
import sys
from pathlib import Path
from unittest.mock import Mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "python-board"))

from outlook_kanban.web_mail_actions import execute  # noqa: E402


def call(service, command, args):
    service._call.side_effect = lambda fn, *rest: fn(*rest)
    return execute(service, command, args, {})


def main():
    service = Mock()
    draft = Mock()
    service._app.CreateItem.return_value = draft
    call(service, "outlook_compose", {"to": " labor@example.test ", "subject": " Termin "})
    service._app.CreateItem.assert_called_once_with(0)
    assert draft.To == "labor@example.test", draft.To
    assert draft.Subject == "Termin", draft.Subject
    draft.Display.assert_called_once_with(False)

    draft.BodyFormat = 1
    draft.Body = "Signatur"
    call(service, "outlook_compose", {"to": "", "subject": "Test", "text": "Termin & Preis\nFreitag"})
    assert draft.Body == "Termin & Preis\nFreitag\r\n\r\nSignatur"

    draft.BodyFormat = 2
    draft.HTMLBody = ""
    call(service, "outlook_compose", {"subject": "Test", "text": "Betrag < 5"})
    assert "<p>Betrag &lt; 5</p>" in draft.HTMLBody
    empty = Mock()
    try:
        call(empty, "outlook_compose", {"to": "", "subject": "  "})
    except ValueError as error:
        assert "Betreff" in str(error), error
    else:
        raise AssertionError("Leerer Betreff muss scheitern")
    empty._call.assert_not_called()

    blank = Mock()
    blank_draft = Mock()
    blank._app.CreateItem.return_value = blank_draft
    call(blank, "outlook_compose", {"to": "", "subject": "Nur Betreff"})
    assert "To" not in vars(blank_draft), vars(blank_draft)
    assert blank_draft.Subject == "Nur Betreff"
    blank_draft.Display.assert_called_once_with(False)
    print("OK – outlook_compose setzt Empfänger und Betreff und zeigt die neue Mail.")


if __name__ == "__main__":
    main()
