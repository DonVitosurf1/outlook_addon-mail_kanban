# Abnahme im eigenen Windows-Profil

## Live-Abnahme der nativen Nachrichtenfenster am 4. Dezember 2026

Geprüft mit klassischem Outlook 16.0.0.20527 im angemeldeten Windows-Profil. Der lokale Python-Host des Mail-Boards hat das echte Postfach geladen. Als Ausgangsnachricht diente eine bereits gelesene Mail.

| Prüfweg | Ergebnis |
|---|---|
| Mailkarte öffnen und „In Outlook öffnen“ wählen | Das native Nachrichtenfenster zeigte dieselbe Outlook-EntryID. Die Mail blieb gelesen. |
| Antworten, allen antworten und weiterleiten | Alle drei Aktionen öffneten einen bearbeitbaren Outlook-Entwurf. Die Antwortfenster enthielten Empfänger, das Weiterleitungsfenster hatte ein leeres Empfängerfeld. |
| Nachfassentwurf mit Textbaustein | Der gewählte Baustein stand im nativen Nachrichtentext. Geprüft mit vereinheitlichten Leerzeichen und Zeilenumbrüchen. |
| Neue Mail über den Board-Befehl für Entwürfe | Das native Fenster enthielt den Prüfbetreff und den Prüftext. Das Empfängerfeld war leer. Das Betrefffeld war im Windows-Barrierefreiheitsbaum erreichbar. |
| Anderen Zielordner wählen und abbrechen | Der Dialog nannte das gewählte Ziel. „Abbrechen“ hatte den Tastaturfokus. Nach dem Abbruch zeigten Board und Outlook wieder den ursprünglichen Ordner. |

Alle Testentwürfe dieses Fenstertests wurden verworfen. Am Ende waren wie vor dem Test null Nachrichtenfenster geöffnet.

## Live-Abnahme von Verschieben, Rückgängig und Projektänderungen am 4. Dezember 2026

Im Standardpostfach wurde ausschließlich der Testbereich „Mail-Board Abnahme 20261204-164411“ bearbeitet. Zwei unversendete Testmails lagen zu Beginn in „Quelle“ und „Projekt“. Die Bedienung erfolgte im Board, die unabhängige Kontrolle direkt über das Outlook-Objektmodell.

| Aktion im Board | Bestätigter Zustand in Outlook |
|---|---|
| Testmail von „Quelle“ nach „Ziel“ verschieben und bestätigen | Quelle leer, genau eine Testmail im Ziel. |
| Mail-Verschiebung rückgängig machen | Dieselbe Testnachricht wieder in „Quelle“, Ziel leer. |
| Unterordner anlegen und Projekt umbenennen | Neuer Projektname sichtbar. Testnachricht und Unterordner gehörten weiterhin zum Projekt. |
| Projekt abschließen | Projekt unter „_Abgeschlossen“ mit Testnachricht und Unterordner. |
| Abgeschlossenes Projekt wieder öffnen | Projekt samt Inhalt wieder im ursprünglichen Testbereich. |
| Abschluss und Umbenennung nacheinander zurücknehmen | Projekt zurück am ursprünglichen Ort, anschließend wieder mit dem ursprünglichen Namen. |

Beim ersten Versuch verweigerte der Python-Host die bestätigte Umbenennung, weil der Dialog keinen Schreibstapel eröffnet hatte. Anlegen und Umbenennen verwenden jetzt die gemeinsamen Schreibfunktionen. Der Dialog gibt seine Bedienelemente erst nach Abschluss des laufenden Auftrags wieder frei. Die anschließende Live-Prüfung bestand. Nach der Abnahme wurde der Testordner mit beiden Testmails in „Gelöschte Elemente“ verschoben. Dort wurde der Inhalt kontrolliert. Am ursprünglichen Ort war der Ordner entfernt.

Die Prüfliste gilt für Mail-Board 0.2.2 und klassisches Outlook für Windows. Im eingerichteten Profil zwei Testordner, ein entbehrliches Projekt und mehrere entbehrliche Mails verwenden. Nach Schreibaktionen auch den tatsächlichen Zustand in Outlook prüfen. Für Rückmeldungen Paketversion, Windows- und Outlook-Version sowie gegebenenfalls den Wortlaut der Meldung angeben.

| Erledigt | Ablauf | Erwartetes Ergebnis |
|---|---|---|
| ☐ | In klassischem Outlook eine Testmail bereitlegen, ZIP vollständig entpacken und Mail-Board.exe starten. | Die vier Spalten erscheinen. Die App verbindet sich automatisch. Betreff und Absender der echten Testmail sind sichtbar und das Original lässt sich in Outlook öffnen. |
| ☐ | Die App bei tatsächlich nicht verfügbarem Profil starten. Anschließend das Profil in klassischem Outlook öffnen und im Board erneut verbinden. | Beim Fehler bleiben die vier Spalten leer, die App nennt den Grund. Nach dem erneuten Verbinden erscheinen die echten Mails. |
| ☐ | Werkzeuge → Beispielpostfach öffnen. Eine Beispielkarte verschieben, den Status ändern und rückgängig machen. Im Werkzeugmenü die verfügbaren Aktionen prüfen. | Die Ansicht kennzeichnet die Beispiele. Postfachgebundene Mail- und Projektwerkzeuge stehen hier für Schreibzugriffe auf Outlook nicht zur Verfügung. Echte Mails und Ordner bleiben unberührt. |
| ☐ | Testordner als Board- und Vorschlagsziel wählen. Bei passendem Betreff einen Ablagevorschlag mit ausgeschalteter KI anfordern. | Ein nachvollziehbarer Vorschlag erscheint. Bei unklarem Ergebnis lässt sich ein Ziel manuell wählen. |
| ☐ | Verschieben freigeben, zunächst im Bestätigungsdialog abbrechen, dann erneut vorschlagen und bestätigen. | Nach Abbruch liegt die Mail im ursprünglichen Ordner. Nach Bestätigung liegt sie genau einmal im gewählten Ziel. |
| ☐ | Board aktualisieren, Strg+Z drücken und beide Ordner in Outlook kontrollieren. | Die Nachricht kehrt in ihren ursprünglichen Ordner zurück. Das funktioniert auch bei geänderter Outlook-EntryID. |
| ☐ | Zwei Karten gemeinsam bearbeiten, eine parallel in Outlook verschieben und die Boardaktion zurücknehmen. | Das Board meldet Teilfehler, liest den Postfachstand neu ein und kann bestätigte Änderungen zurücknehmen. |
| ☐ | Status, Notiz und Frist ändern und zurücknehmen. Eine Mail mit schon vorhandenen Kategorien verwenden. | Vorhandene fremde Kategorien und Fachdaten bleiben erhalten. Nach erneutem Laden stimmen Board und Outlook überein. |
| ☐ | Eine wartende Nachricht beantworten lassen, Gesendet ohne Antwort und Warten-Hygiene öffnen. Einen Nachfassentwurf erstellen. | Eine passende Antwort wird zugeordnet. Der Entwurf ist in Outlook editierbar und wird erst durch den eigenen Versand verschickt. |
| ☐ | Outlook schließen oder mit einem modalen Dialog beschäftigen. Board aktualisieren, Outlook wieder öffnen bzw. Dialog schließen und erneut laden. | Das Board bleibt bedienbar, erklärt den Fehler und lädt anschließend ohne Neustart. |
| ☐ | Falls vorhanden, lokale KI mit laufendem Ollama testen, danach den Dienst beenden. | Auswertung oder Entwurf erscheint bei verfügbarem Modell. Das Board bleibt bei Ausfall für die manuelle Arbeit bedienbar. |
| ☐ | Unter **Einstellungen → Darstellung** die Board-Skalierung ändern, neu starten und lange Betreffzeilen lesen. Zusätzlich Strg+Plus, Strg+Minus und Strg+0 prüfen. | Die zuletzt gewählte Prozentzahl bleibt nach dem Neustart aktiv. Suche, Fokusmarkierungen und horizontales Scrollen bleiben erreichbar. |
| ☐ | Auf dem zweiten Monitor schließen, neu starten, erneut schließen und den Monitor trennen. | Größe und Position werden wiederhergestellt. Mit nur einem Monitor bleibt das Fenster erreichbar. |
| ☐ | Während einer bestätigten Sammeländerung auf das Fenster-X klicken und anschließend in Outlook prüfen. | Der Fenstertitel meldet die laufende Änderung. Die App schließt nach Abschluss des Stapels. |
| ☐ | Sicherungs-ZIP aus den lokalen Daten exportieren und eine Kopie importieren. | Vorherige Einstellungen können zurückgeholt werden. Der Import löst keine Postfachoperation aus. |

## Regressionen im eigenen Testordner

| Erledigt | Ablauf | Erwartetes Ergebnis |
|---|---|---|
| ☐ | Eine Notiz im Board ändern. Vor Strg+Z denselben Wert im Outlook-Benutzerfeld erneut ändern und speichern. Mit Kategorie und Status wiederholen. | Die Rücknahme bewahrt die neueren Outlook-Änderungen. Ein Konflikt bleibt für den Nutzer sichtbar. |
| ☐ | Ein Testprojekt umbenennen, anschließend abschließen und beide Vorgänge nacheinander zurücknehmen. | Die Rücknahme findet das Projekt auch dann, wenn Outlook beim Verschieben eine neue Ordner-ID vergeben hat. Am Ende stimmen Projektname, Ort und Steckbriefzuordnung. |
| ☐ | Eine Mail ohne Statuskategorie in der Ordnergruppierung in die Spalte Offen eines anderen Testordners ziehen. | Die Mail liegt im gewählten Ziel und trägt in Outlook die explizite Statuskategorie Offen. Eine Rücknahme stellt den ursprünglichen Ordner und die vorherigen Kategorien wieder her. |
| ☐ | Beim Verteilen mehrere Mails markieren und verschiedene Zielordner wählen. Den Bestätigungsdialog prüfen, zunächst abbrechen und anschließend wiederholen. | Die Bestätigung zeigt die betroffenen Ziele und die jeweils zugeordneten Mails oder deren Anzahl. Abbrechen führt keine Verschiebung aus. Nur bestätigte Mails werden verteilt. |
| ☐ | Bei eingeschaltetem Aktualisierungsintervall eine Karte fokussieren. In Outlook eine weitere Mail in den sichtbaren Bestand aufnehmen. Mit aktivem Suchfeld wiederholen. | Der Bestand wird auch mit fokussierter Karte oder Suche aktualisiert. Suchtext, Fokus und weiter vorhandene Auswahl bleiben während der Aktualisierung nutzbar. |
| ☐ | Den Ablagezähler im Wochenblick notieren, eine Mail in einen Lernordner ablegen und Strg+Z drücken. Mit einer Archivablage wiederholen. | Eine gezählte Ablage erhöht den Wochenzähler und ihre erfolgreiche Rücknahme zieht den Zuwachs ab. Eine ungezählte Archivablage und ihre Rücknahme ändern den Zähler nicht. |
| ☐ | Einrichtung Schritt 7 mit einem Posteingang von mehreren hundert Mails, darunter viele mit Status „Erledigt“, „Posteingang lesen“ wählen. Mit deutscher und einer anderen Windows-Ländereinstellung wiederholen. | Die gelesene Anzahl stimmt mit den Mails ohne Status im Posteingang überein, keine fehlt und keine erscheint doppelt. Das Lesen wird bei späteren Seiten nicht spürbar langsamer (Fortsetzungspunkt mit Einschränkung auf die Empfangszeit). |
| ☐ | Einrichtung Schritt 1 und 4 öffnen. Anschließend das Board mehrfach aktualisieren. | Die Spalte „Mails“ in Schritt 1 und die Anzahlen in Schritt 4 stimmen mit Outlook überein. Beim Aktualisieren zählt das Board keine Ordner: das Laden der Ordnerliste bleibt auch bei vielen großen Ordnern schnell. |
