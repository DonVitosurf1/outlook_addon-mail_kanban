# Projektordner, Tastenkürzel und ältere Mails

## Bedienung

- In der Ordnerleiste lassen sich Projektordner per Schaltfläche anheften und lösen. Angeheftete Ordner stehen zuerst und öffnen dieselbe Ordneransicht wie bisher. Die Auswahl wird pro Postfach gespeichert. Gleichnamige Ordner werden anhand ihrer Outlook-Kennung unterschieden.
- In der Kürzelübersicht lassen sich Wiedervorlage, Nachfassen, Fokus und Vorschau neu belegen und einzeln zurücksetzen. Bereits belegte Kombinationen werden mit der zugehörigen Aktion angezeigt. Hilfe, Menüs, Befehlspalette und Tastaturbedienung verwenden dieselbe wirksame Belegung. Eingabefelder behalten ihr übliches Verhalten.
- In der Projektordneransicht lädt „Ältere Mails laden“ jeweils bis zu 50 weitere Nachrichten desselben Ordners. Auswahl und Leseposition bleiben erhalten. Am Ordnerende zeigt die Ansicht an, dass alle verfügbaren Nachrichten geladen sind. Ein Fehler lässt sich erneut versuchen. Nach dem Wechsel in einen anderen Ordner werden verspätete Ergebnisse verworfen.

## Technischer Rahmen und Abnahme

Die gemeinsame Weboberfläche bedient die Desktop- und Python-Version. Beide Outlook-Anbindungen unterstützen das portionsweise Lesen. Die Reihenfolge muss auch bei identischem Empfangszeitpunkt stabil sein. Eine Nachricht darf nach erneutem Laden nur einmal erscheinen. Das normale Laden des Boards und dessen Zeitfenster bleiben eigenständig.

Automatisierte Tests prüfen die Trennung nach Postfach, Tastenkonflikte und Zurücksetzen sowie Seitengrenzen, Ordnerwechsel und wiederholtes Laden. Ein Bedienungstest prüft die drei Abläufe über die sichtbaren Steuerelemente.
