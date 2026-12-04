# Sicherheitslücken melden

Bitte melde eine Sicherheitslücke **nicht** als öffentliches Issue.

Nutze stattdessen im GitHub-Repository **Security → Report a vulnerability**. Die Meldung ist dann nur für die Betreuer sichtbar. Hilfreich sind:

- betroffene Version (steht unter **Werkzeuge → Was ist neu**) und Startweg (Desktop-App oder Python-Board)
- Schritte zum Nachstellen, möglichst mit dem Beispielpostfach statt mit echten Mails
- was ein Angreifer damit erreichen könnte

## Unterstützte Versionen

Unterstützt wird nur das Release **„aktuell“**. Es wird bei jedem Push auf `main` neu gebaut. Korrekturen erscheinen dort und nicht als Nachbesserung älterer Pakete.

## Was besonders zählt

- Wege, auf denen Mailinhalte den Rechner verlassen, obwohl die lokale KI auf Loopback beschränkt ist
- Schreibaktionen in Outlook (Verschieben, Kategorien, Entwürfe), die ohne Bestätigung oder an der Rücknahme vorbei laufen
- Inhalte aus Mails, die im Board als Code oder HTML ausgeführt werden
- die Outlook-Brücke (`outlook-test/`, `outlook-server/`) und das Python-Board, sofern sie Befehle von außerhalb des Rechners annehmen
