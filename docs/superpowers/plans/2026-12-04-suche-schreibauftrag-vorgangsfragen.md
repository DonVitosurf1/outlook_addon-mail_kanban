# Implementierungsplan für Suche, Schreibauftrag und Vorgangsfragen

> Ausführung über Superpowers Subagent-Driven Development oder Executing Plans. Jede Aufgabe bekommt zuerst einen beobachteten fehlschlagenden Verhaltenstest.

**Ziel.** Alle drei Funktionen des freigegebenen Entwurfs im bestehenden Mail-Board bereitstellen.

**Architektur.** TypeScript übernimmt Suche, Darstellung und Quellenprüfung. Python und Rust nutzen für die beiden Modellfunktionen dieselben JSON-Verträge und Promptdefinitionen. Für den vorhandenen Arbeitsstand werden angrenzende Änderungen anderer Arbeiten beim Integrieren berücksichtigt.

## 1. Hybride Suche

- [ ] In `tests/semantic-search-smoke.py` einen Suchlauf für `ANG-4711` mit einem exakten Treffer ohne Einbettung, einem doppelten und einem rein semantischen Treffer ergänzen. Reihenfolge und einmaliges Auftreten je Karte prüfen. Den neuen Test gegen die bisherige Suche ausführen und das Scheitern nachweisen.
- [ ] In `src/board.ts` dasselbe Wortprädikat für Treffer und Rang an `src/semantic-search.ts` liefern. Die Semantiksuche vereinigt die Treffer nach Mail-ID. Die Sortierung in `src/views.ts` priorisiert Worttreffer innerhalb der Gruppe und erhält bei Gleichstand die bestehende Reihenfolge. Suchwechsel, Zwischenstand und Modellfehler müssen weiterhin Worttreffer zeigen.
- [ ] Build und Such-Smoke-Test ausführen. Die bestehende Prüfung für Escape und ähnliche Mails muss ebenfalls bestehen.

## 2. Einmaliger Schreibauftrag

- [ ] Den manuellen Ablauf mit synthetischer Mail prüfen. Beim ersten Modellfehler bleibt „Donnerstag anbieten“ stehen, beim erfolgreichen Wiederholen landet die Anweisung im Prompt, danach ist das Feld leer. Ein automatischer Entwurf und der nächste manuelle Standardentwurf enthalten keinen Auftrag. Fehlende Funktion zuerst nachweisen.
- [ ] In `src/ai.ts` das beschriftete Feld an Mail und aktive Quelle binden. Dem manuellen Aufruf von `ai_reply_start` optional `instruction: string` mitgeben. Bestehende Standardentwürfe und automatische Aufrufe bleiben kompatibel. Ein verspäteter Abschluss darf keine neuere Eingabe löschen.
- [ ] In `src-tauri/src/ai.rs`, `src-tauri/ollama/src/lib.rs` und `python-board/outlook_kanban/web_ai_chat.py` den Auftrag optional in den Antwortkontext übernehmen. Die gemeinsame Promptdefinition in `python-board/outlook_kanban/ai_prompts.json` und die Vertragsbeispiele in `tests/fixtures/ai-requests.json` für beide Fälle prüfen. Vorschau, Bearbeitung, Übergabe an Outlook und Änderungsstatistik durch den bestehenden Pfad führen.
- [ ] Die neuen Ablauftests und die Prompt-Vertragsprüfungen in beiden Laufzeiten ausführen.

## 3. Belegte Vorgangsfragen

- [ ] Einen neuen Verhaltenstest mit zwei Vorgängen und synthetischen Mails schreiben. Gültige Quelle anklicken, fremde ID und erfundenes Zitat verwerfen, fehlende Belege anzeigen und eine verspätete Antwort nach Postfachwechsel ignorieren. Eine vorläufige und eine später bestätigte Zusage als getrennte Belege prüfen. Fehlende Funktion nachweisen.
- [ ] In `src/cases.ts` beim geöffneten Vorgang dessen geladene Mails mit `caseMails` bestimmen. Ein eigenes Modul `src/case-question.ts` übernimmt Frage, Quellenauswahl und Ergebnis. Vorhandenes Modellkontextbudget berücksichtigen, Betreff, Absender, Datum und Originaltextausschnitte übergeben und den tatsächlich verwendeten Umfang anzeigen.
- [ ] `ai_case_question` in den Python- und Tauri-Befehlslisten registrieren und über die vorhandenen lokalen Modellclients ausführen. Der Vertrag enthält `question` und `sources`. Die Antwort enthält `claims` mit je `text` und `evidence` aus `sourceId` und `quote`. Dieselben synthetischen Anfrage- und Antwortbeispiele in beiden Laufzeiten testen.
- [ ] Vor dem Anzeigen pro Aussage mindestens ein gültiges Belegpaar aus dem übergebenen Ausschnitt verlangen. Beleg als Text rendern und über `onPick` nach erneuter Zugehörigkeitsprüfung öffnen. Beim Wechsel von Quelle oder Vorgang alte Ergebnisse verwerfen. Ein Modellfehler erlaubt einen neuen Versuch.
- [ ] Den neuen Test, die bestehenden Vorgangstests und die beiden Backend-Vertragstests ausführen.

## Abschlussprüfung

- [ ] `npm test` und `npm run build` ausführen. Rust-Tests des Ollama-Crates, Python-Vertragstests und die betroffenen Browser-Smokes ausführen und Ergebnisse je Laufzeit dokumentieren.
- [ ] Änderungen auf Themenumfang und Kompatibilität zum parallel bearbeiteten Arbeitsstand prüfen. Lokal nicht ausführbare Prüfungen mit ihrem konkreten Grund benennen.
