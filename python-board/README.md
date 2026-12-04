# Mail-Board über Python starten

Das Python-Paket vollständig entpacken. Im Quellprojekt zuerst `npm ci` und `npm run build` ausführen. Für einen anderen Rechner erzeugt `npm run python:zip` die Datei `downloads/Mail-Board-Python.zip`.

1. Für einen Test mit Beispieldaten `Mail-Board.cmd demo` starten. Dafür genügen Python 3.11 oder neuer und Edge oder Chrome.
2. Für das echte Postfach klassisches Outlook mit dem gewünschten Profil öffnen. Falls dem verwendeten Python das Modul pywin32 fehlt, einmal `Mail-Board.cmd einrichten` ausführen. Pip installiert es unter `.mail-board` neben dem Starter.
3. `Mail-Board.cmd` doppelklicken. Unten in der Seitenleiste erscheint nach erfolgreichem Lesen „Klassisches Outlook · Python-Server“. Bei einem Outlook-Fehler bleibt das Board offline. Das Konsolenfenster während der Arbeit geöffnet lassen. Zum Beenden das Browserfenster schließen und in der Konsole Strg+C drücken.

`Mail-Board-mit-Server.cmd` ist ein zweiter Name für denselben Start. Die Interpreterwahl erfolgt über `MAILBOARD_PYTHON`, die projektlokale `.venv`, das Blender-Python unter `USB_PORTABLE_APPS` oder `python` im Suchpfad. `MAILBOARD_BROWSER` kann auf die Programmdatei von Chrome oder Edge zeigen. Der Starter verwendet auf dem Stick bevorzugt Chrome Portable und anschließend einen vorhandenen Edge oder Chrome.

Das Browserprofil mit den Board-Einstellungen, temporäre Dateien und der lokale Modellcache liegen unter `.mail-board`. Der Host belegt Loopback-Port 41963 für eine Instanz. Outlook-Aufrufe erfordern die lokale Board-Herkunft und die vom Starter eröffnete Sitzung. Beim Neuladen erhält die Seite eine neue Schreibsitzung. Im Demomodus wird kein Outlook-Worker erzeugt.

## Aus der Python-Version übernommen

Die Module in `outlook_kanban` stammen aus [Outlook-Kanban, Stand f1d5061](https://github.com/DonVitosurf1/outlook-addin_mail-kanban-board/tree/f1d5061/outlook_kanban). Das Board verwendet den COM-Worker, die geprüfte Store-/Ordner-/Mail-Zuordnung, die Schreibfreigabe je Stapel und die neue EntryID aus dem Verschiebebeleg für Strg+Z. Der Host verwendet die Laufzeitkonfiguration der Referenz. Die Oberfläche dieses Projekts verwaltet die Einstellungen. Das separate native Outlook-Testfenster gehört zum Tauri-Start.

## Mit einem Testordner prüfen

Eine entbehrliche Mail öffnen, im Detailfenster einen Testordner wählen und zunächst abbrechen. Die Mail muss im ursprünglichen Ordner bleiben. Erneut wählen und bestätigen. Den Zielordner in Outlook kontrollieren, das Board aktualisieren und Strg+Z drücken. Die Mail muss genau einmal im ursprünglichen Ordner liegen.
