# Datenschutz

Mail-Board arbeitet auf deinem Rechner. Es gibt kein Konto bei uns, keine Werbung und keine Nutzungsstatistik.

## Was wo liegt

- **Mails, Anhänge, Kategorien, Notizen und Fristen** liegen in deinem Outlook-Profil. Das Board liest und schreibt sie über klassisches Outlook für Windows und legt keine eigene Kopie des Postfachs an.
- **Einstellungen, Regeln, Steckbriefe, Lernbeispiele und KI-Ergebnisse** speichert die Desktop-App im lokalen Speicher ihrer WebView (Windows-Benutzerprofil). Das Python-Board legt sie im Ordner `.mail-board` neben dem Programm ab.
- **Berechnete Vektoren** für die Bedeutungssuche liegen im Unterordner `embeddings-v1` des lokalen App-Datenverzeichnisses.

Details zu Sicherung und Umzug stehen in [docs/DATEN.md](docs/DATEN.md).

## Was den Rechner verlässt

- **Lokale KI:** Mailinhalte gehen nur an einen Modellserver auf diesem Rechner (`localhost`, `127.0.0.1` oder `[::1]`). Andere Adressen lehnt die App ab. Inhalte erhält nur ein Modell, für das der Server lokale Gewichte nachweist.
- **Capacities (optional):** Erst wenn du unter **Werkzeuge → Outlook und lokale KI** einen Capacities-Token hinterlegst und eine Mail oder einen Vorgang bewusst übernimmst, sendet das Board diese Daten an `api.capacities.io`. Bei einer Mail sind das Betreff, Absender, Empfänger, Status, Eingangsdatum, Kartennotiz, Anhangnamen und der Mailtext. Ohne Token findet keine Verbindung statt.
- **Sonst nichts.** Die App sucht nicht selbst nach Updates und lädt keine Modelle herunter. Den Befehl dafür zeigt sie nur zum Kopieren an.

## Exportieren und löschen

- **Werkzeuge → Lokale Daten und Textbausteine** exportiert alle Boarddaten als ZIP und spielt sie wieder ein.
- Zum vollständigen Löschen die App schließen und das lokale App-Datenverzeichnis der Desktop-App bzw. den Ordner `.mail-board` des Python-Boards entfernen. Das Outlook-Postfach bleibt davon unberührt.
- Eine exportierte ZIP-Datei kann Adressen, Steckbriefe und Mailauszüge enthalten. Sie gehört an einen geschützten Speicherort.
