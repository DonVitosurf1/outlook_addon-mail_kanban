# Implementierungsplan für vier KI-Aktionen im Mail-Board

Grundlage ist der freigegebene [Entwurf](../specs/2026-12-04-mail-aktionen-design.md). Frontend in TypeScript, lokales Modell über die vorhandenen Python- und Rust-Anbindungen, Outlook über Python-COM bzw. den C#-Helfer. Bestehende uncommittete Änderungen an den Vorgangsansichten sind bei der Integration einzubeziehen.

## 1. Gemeinsame KI-Aktionen

- [ ] Vertragstests für die Aktionen revise, compose, translate und findings in beiden Modellanbindungen ergänzen. Gemeinsame Fixtures prüfen Eingabetext, freie Anweisung, Vorgangskontext und Ausgabeformat. Ein erfundenes Zitat darf im Ergebnis nicht erscheinen. Fehlerhafte Modellantworten müssen von einer gültigen leeren Fundliste unterscheidbar sein.
- [ ] Tests zunächst rot ausführen. In python-board/outlook_kanban/ai_prompts.json die vier Prompts definieren. In web_ai_chat.py sowie src-tauri/ollama und src-tauri/src/ai.rs die Aktion ai_mail_action anbinden, in main.rs registrieren. Die Aktion wählt ihr Schema serverseitig. Nur deutsche Erklärungen und wörtlich belegte Textstellen für findings zulassen.
- [ ] Dieselben Fixtures auf beiden Laufzeitpfaden grün prüfen.

## 2. Antwort überarbeiten

- [ ] UI-Test für den Weg „Entwurf bearbeiten → Kürzen → Vorherige Fassung“ mit manuell eingetragenem Termin. Testfälle für laufende Anfrage mit zwischenzeitlicher Änderung, Kartenwechsel und Modellfehler ergänzen und rot ausführen.
- [ ] In src/ai.ts am vorhandenen Antworteditor Kürzen, Nur Rechtschreibung und ein freies Anweisungsfeld ergänzen. Beim Start sichtbaren Text erfassen. Vor Übernahme Karte, Editor und Bearbeitungsstand prüfen. Bei erfolgreicher Anwendung exakten Ausgangstext für die Rücknahme halten.
- [ ] Editorprüfungen einschließlich bestehender Outlook-Übergabe grün ausführen.

## 3. Mail aus Vorgangsschritt

- [ ] In tests/compose-smoke.py und outlook-test/tests/Contracts.cs den alten Aufruf und die Übergabe eines bearbeiteten mehrzeiligen Textes mit Sonderzeichen prüfen. Im Vorgangs-Smoke-Test beide Einstiege, Vorschau, manuelle Änderung und weiterhin offenen Schritt abdecken. Neue Fälle rot ausführen.
- [ ] composeMail(to, subject, text?) in src/board.ts über outlook_compose mit optionalem Text bis Python und Rust/C# durchreichen. Bestehende Funktionen zum Einfügen von Entwurfstext und zum Umgang mit Outlook-Signaturen verwenden. Kein implizites Versenden oder Abhaken.
- [ ] In src/case-steps.ts und src/cases.ts dieselbe Vorschau am offenen Schreibpunkt anbieten. Beim Klick Empfänger, Betreff und Kontext des ausgewählten Vorgangs an compose geben. Die Übernahme liest den aktuellen Text aus der Vorschau. Vertragstests und UI-Test grün ausführen.

## 4. Übersetzung und Auffälligkeiten im Leser

- [ ] Lesertests für einen Text über 1500 Zeichen, Rückkehr zum exakten Original, gekennzeichnete Teilansicht, leeren Text und veraltete Antwort nach Kartenwechsel rot ausführen. Fundliste mit echtem und erfundenem Zitat prüfen.
- [ ] Einen lesenden Outlook-Aufruf für den Nachrichtentext anhand der Identität der ausgewählten Mail in Python und Rust/C# ergänzen. Bereichsgrenzen explizit mitliefern. Beim Fehlschlag nur einen sichtbar als Ausschnitt gekennzeichneten vorhandenen Vorschautext verwenden.
- [ ] In src/board.ts beim Aufbau des Lesebereichs beide Aktionen einhängen. Modellantworten als Text rendern. Originaldaten erhalten. Jede Anfrage an die geöffnete Karte und aktuelle Ansicht binden. Nur tatsächlich geprüften Text zur Zitatvalidierung verwenden.
- [ ] Leser- und Navigationsprüfungen grün ausführen.

## Abschluss und Review

- [ ] npm test und npm run build ausführen. Python-Smokes für KI, Vorgänge, Compose und Leser über die projektüblichen Aufrufe prüfen, Rust-Tests und C#-Vertragstests für den Desktop-Pfad ausführen.
- [ ] Den gesamten Diff auf Quellenwechsel, ungewollte Schreibzugriffe, Parallelität und Kompatibilität der alten Compose-Aufrufe prüfen. Ergebnisse simulierter und echter Outlook-Prüfungen im Abschluss klar benennen.
