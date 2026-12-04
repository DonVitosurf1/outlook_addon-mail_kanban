# Design- und Layoutreview des Mail-Boards

Stand 4. Dezember 2026. Grundlage sind die lokale Browserfassung, das Beispielpostfach mit 14 Mails und die Implementierung der Outlook-abhängigen Bereiche. Die Hauptprüfung lief bei 1234 × 931 Pixeln im Laptop-Profil. Zusätzlich wurde die Boardbreite in vier eingebetteten Fenstergrößen gemessen. Die lokalen Mobbin-Anleitungen dienten der Eingrenzung und der Formulierung. Für einen Vergleich mit konkreten Mobbin-Screens fehlte die Suchverbindung.

## Was zuerst geändert werden sollte

1. **Die Überschrift muss dem gewählten Arbeitsbereich folgen.** Beim Wechsel vom Board zu Kalender, Vorgängen und Routinen bleiben „Alle Mails“, „14 von 14 Mails“ und „Morgen-Triage starten“ über dem neuen Inhalt stehen. Im Kalender erscheint „Wochenkalender · KW 49“ erst darunter. Die gewählte Ansicht sollte die Hauptüberschrift liefern. Den Postfachkontext klein beibehalten, den Mailzähler auf Ansichten mit Mailtreffern beschränken. Abnahme durch Wechsel aller vier Reiter bei aktivem Ordnerfilter.
2. **Die Ordnernamen brauchen mehr Platz.** Schon bei 1234 Pixeln trennt die Seitenleiste „Posteingang“ vor „ng“ und „Organisation“ vor dem letzten Buchstaben. Zähler und Stern belegen eigene Fläche. Die Standardbreite erhöhen oder den Stern platzsparender anordnen. Lange Projektnamen am Zeilenende kürzen und den vollen Namen bei Fokus und Mauszeiger zugänglich machen. „Posteingang“ sollte im Laptop-Standardprofil vollständig lesbar sein.
3. **Die Einstellungen brauchen direkte Einstiege.** „Outlook und lokale KI“ hat im Prüffenster 836 Pixel sichtbare Höhe bei 1785 Pixeln Inhalt. Zwischen Outlook-Optionen und KI-Einstellungen steht die ausführliche Erklärung zum Capacities-Token. Oben „Outlook“, „Capacities“ und „Lokale KI“ als anwählbare Abschnitte anbieten. Die ausführliche Erklärung gehört neben das betreffende Feld hinter „Was wird übertragen?“. Abnahme durch die Aufgabe, vom Board aus eine Modelleinstellung zu finden und zum Board zurückzukehren.
4. **Bei schmalen Fenstern müssen alle Status erreichbar und erkennbar sein.** Im 390-Pixel-Testrahmen hatte das Board 355 Pixel sichtbare Breite für 763 Pixel Inhalt. Bei 768 Pixeln waren es 733 für 763, bei 1024 und 1440 passten alle Spalten. Einen anwählbaren Status mit Kartenzahl über dem horizontalen Board anbieten. So lässt sich „Erledigt“ auch dann direkt öffnen, wenn die Spalte außerhalb des Ausschnitts liegt.

## Weitere Befunde nach Arbeitsablauf

| Bereich | Beobachtung und Vorschlag |
|---|---|
| Einstieg, Einführung, Start und Hilfe | Der Startdialog zeigt Fälliges und Routinen vor den Auswertungen. Diese Reihenfolge beibehalten. „Warten-Hygiene“ durch „Wartende Mails prüfen“ ersetzen. Das passt zum Inhalt „Ohne Nachfassfrist“. In den Tastenkürzeln stehen 1900 Pixel Inhalt in 836 Pixeln sichtbarer Höhe. Suchfeld oder Sprungmarken nach Aufgabe ergänzen. |
| Suche, Ansichten, Ordner und Befehle | Die Seitenleiste heißt „Ansichten“, das Filtermenü „Ansicht“, und daneben stehen vier Ansichtsreiter. Das Filtermenü nach seiner Aufgabe benennen, etwa „Filtern und gruppieren“. In „Befehl suchen“ gemischte Treffer nach Aktion, Ordner und gespeicherter Sicht gliedern. |
| Karten, Auswahl und Kontextaktionen | Der Betreff steht vor Absender und Datum. Diese Reihenfolge beibehalten. Bei Karten mit mehreren Kennzeichen zuerst den nächsten Handlungstermin zeigen. Betreff, Absender und Termin sollten beim Vergleich zweier benachbarter Karten an vergleichbaren Stellen stehen. |
| Morgen-Triage | Schritt 1 nennt die eine zu prüfende Karte, erklärt die Regeln und zeigt anschließend ein Briefing mit sechs Kennzahlen und weiteren Nachrichten. Die aktuelle Arbeitsliste direkt nach Schritt und Fortschritt platzieren, das Briefing auf Wunsch aufklappen. |
| Wochenkalender | Im Beispiel steht ein Nachfasstermin am Sonntag. Sechs leere Tage tragen jeweils einen einzelnen Strich. Heute und Tage mit Terminen optisch priorisieren. Die Datumsüberschrift pro Tag beim Umbruch erhalten. |
| Vorgänge und Routinen | Beim Öffnen der Vorgänge steht neben der Auswahl bereits das Formular „Neuer Vorgang“. Bei vorhandenen Vorgängen reicht zunächst eine Schaltfläche zum Anlegen. Bei Routinen wiederholen Einleitung und Leerzustand Teile der Erklärung. Das konkrete Montagsbeispiel neben dem Anlegeformular genügt für den Einstieg. |
| Maildetails, Verlauf, Anhänge und Board-Aktionen | Betreff, Absender, Datum und Nachricht sind klar lesbar. Verlauf und zugehörige Anhänge lassen sich getrennt öffnen. Ein einzelner Dateiname erscheint als kleines Kennzeichen, ähnlich den Kategorien. Eine Dateizeile mit Dateiname und erkennbarer verfügbarer Aktion würde die Bedeutung klären. Die Position „1 von 14“ beim Blättern erhalten. |
| Aufgaben, Entwürfe und KI in den Maildetails | Unter der Nachricht folgen Board-Aktionen, Ablagevorschlag und Vorgangsschritte. Den offenen nächsten Schritt samt Fälligkeit im Kopf des Aufgabenbereichs zeigen. Analyse und ähnliche Mails bei Bedarf öffnen. Im Beispiel erklärt ein Hinweis, weshalb Antworten und Weiterleiten ein verbundenes Outlook benötigen. Diese Rückmeldung erhalten. |
| Übersicht und Auswertungen | Wochenblick, KI-Qualität und Ablage-Auswertung haben eigene Überschriften und einen Rückweg. Der Wochenblick nennt seine Datengrundlage „Aktuell geladene Karten“. Diese Angabe direkt bei den Zahlen belassen. Beim leeren Ablagebericht einen Einstieg in die zuständige Verbindungseinstellung anbieten. |
| Lokale Daten, Textbausteine und Wiederherstellung | Sicherung, Import, Wiederherstellen und Textbearbeitung teilen ein Fenster. „Textbaustein löschen“ steht direkt bei „Textbaustein speichern“. Wiederherstellung und Löschen räumlich vom häufigen Speichern trennen. Den Namen des betroffenen Bausteins in der Bestätigung nennen. |

## Outlook-abhängige Bereiche und weitere Dialoge

Die folgenden Punkte beruhen auf den Oberflächendefinitionen. Das Beispielpostfach erlaubt keine vollständige Sichtprüfung dieser Abläufe.

| Fenster oder Ablauf | Konkreter Prüfpunkt für die Gestaltung |
|---|---|
| Einrichtung, Profile, Modelle, Vergleich, Lernlauf, Ausreißer und Posteingang | Die Einrichtung hat bereits nummerierte Schritte. Bei langen Ergebnislisten den aktuellen Schritt, den laufenden Vorgang und die nächste Aktion im sichtbaren Bereich halten. In der Demo endet die Einrichtung beim Hinweis auf Outlook. Dort einen direkten Verbindungsweg zeigen. |
| Projektordner und Steckbriefe | Das Werkzeug „Projektordner verwalten“ öffnet „Ordner und Steckbriefe“. Den Einstieg und den Fenstertitel gleich benennen. Steckbrief bearbeiten, Ablageziele wählen und Projekt abschließen als eigene Gruppen führen. |
| Unterteilung, Verteilen und Posteingang aufräumen | Ausgangsordner, betroffenes Ziel und Anzahl bei der abschließenden Aktion wiederholen. Die vorhandene Trennung zwischen sicheren und unsicheren Vorschlägen auch beim Durchsehen einer Sammelaktion erhalten. |
| Gesendet ohne Antwort, Nachfassen und Wiedervorlage | Die Ausgangsmail und das gewählte Datum im selben Blickfeld halten. Deutlich benennen, ob die Aktion nur einen Termin setzt oder einen Outlook-Entwurf öffnet. |
| Zuordnen, Notiz, Fokus, Schnellschritte und Kontextmenü | Dieselbe Handlung aus Kartenmenü, Leser und Befehlssuche gleich benennen. Nach Schließen eines Unterdialogs den Fokus auf die auslösende Karte oder Schaltfläche zurückführen und diesen Weg per Tastatur abnehmen. |
| Verschieben und Bestätigen | „Abbrechen“ erhält beim Öffnen bereits den Fokus. Das erhalten. Die konkrete Zielangabe in der Frage und die Wirkung auf das echte Postfach zusammen prüfen. |

Offen für die visuelle Abnahme sind insbesondere native Outlook-Entwurfsfenster, Live-Daten mit langen Ordnerpfaden, laufende und fehlgeschlagene KI-Aufträge, Dunkelmodus und unterschiedliche Skalierungswerte. Die Breitenmessung betrifft das Board. Sie belegt keine vollständige Bedienprüfung jedes Dialogs bei jeder Fenstergröße.
