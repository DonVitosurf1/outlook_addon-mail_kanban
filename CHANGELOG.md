# Änderungen

Jede Version beginnt mit `## x.y.z`. Die Zeilen mit `- ` zeigt das Board nach einem Update unter „Was ist neu“.

## 0.2.3

- Die Suche versteht zusätzlich "Phrasen in Anführungszeichen", -wort zum Ausschließen (auch -status:erledigt), anhang:ja/nein sowie älter:30 und neuer:7 (Tage). Werte mit Leerzeichen gehen in Anführungszeichen, etwa von:"Max Muster".
- Unter dem Suchfeld erscheinen während der Suche Filter-Chips, die Operatoren ins Feld schreiben: Mit Anhang, Älter als 30 Tage, Letzte 7 Tage und Nur Warten. Bei aktiver Bedeutungssuche (≈) sind sie ausgeblendet, weil Operatoren dort nicht gelten.
- Nach einem Update zeigt das Board einmal, was neu ist. Über Strg+K „Was ist neu“ lässt sich die Liste jederzeit wieder öffnen.
- Ablageregeln ohne Wert (etwa „domain:“ oder „@“) oder mit unvollständiger Adresse werden beim Speichern abgewiesen und nie angewendet.
- Unerwartete Fehler erscheinen als Hinweis, das Board läuft weiter. Eine Karte, die sich nicht anzeigen lässt, erscheint als Platzhalter.
- Neu: Datenschutzhinweise (PRIVACY.md), Meldeweg für Sicherheitslücken (SECURITY.md) und eine Leistungsmessung der Board-Logik (npm run bench).

## 0.2.2

- Board mit vier Statusspalten, Ansichten „Heute dran“, „Fokus“ und „Gesendet ohne Antwort“, Morgen-Triage und Posteingang aufräumen.
- Kalender, Vorgänge mit Checklisten und Routinen als eigene Register.
- Ablagevorschläge aus Regeln, Steckbriefen, gelernten Beispielen und optional einem lokalen Modell.
- Desktop-App für Windows und eigenständiges Python-Browserboard mit demselben Funktionsumfang.
