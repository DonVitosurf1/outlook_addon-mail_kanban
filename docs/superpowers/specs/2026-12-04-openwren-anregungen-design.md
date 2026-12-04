# Anregungen aus OpenWren: Suche, Neuerungen, Regeln, CI, Messungen, Fehler

Stand: 4. Dezember 2026. Quelle der Ideen: das Open-Source-Mailprogramm OpenWren
(VinceGHER/openwren), gelesen in `src/lib/search.ts`, `whatsNew.ts`, `rules.rs`,
`.github/workflows/audit.yml`, `docs/benchmarks.md`, `ErrorBoundary.tsx`, `PRIVACY.md`.

## Absicht

Mail-Board übernimmt sechs bewährte Kleinigkeiten aus OpenWren, die ohne neue
Laufzeitabhängigkeiten und ohne Eingriff in den Outlook-Helfer auskommen. Alles gilt
für die Tauri-App und das Python-Browserboard zugleich, weil beide `dist/board.js` laden.
Die Phishing-Warnung (Punkt 1 der Analyse) ist ausdrücklich nicht Teil davon.

## Ziele, Nicht-Ziele, Anti-Ziele

- Ziele: gezielter suchen; nach Updates sehen, was neu ist; keine sinnlosen
  Ablageregeln; Abhängigkeiten und Actions überwacht; Logik-Leistung messbar;
  ein Fehler legt das Board nicht still; Datenschutz und Sicherheitsmeldungen dokumentiert.
- Nicht-Ziele: Suche über Outlook (Restrict/AdvancedSearch), Messung echter COM-Zugriffe,
  automatische Updates, Telemetrie.
- Anti-Ziele: eine zweite Filterlogik neben dem Menü **Ansicht**; ein „Was ist neu“, das
  bei jedem Start aufpoppt; CI, die bei jeder neuen Meldung ohne Fix den Release blockiert.

## Ansätze (Suche)

- **A, gewählt:** Operatoren werden getippt, das Suchfeld bleibt die einzige Quelle.
  Chips erscheinen nur bei aktiver Suche und schreiben Operatoren ins Feld.
- B, verworfen: Chips als eigene Filterzustände wie bei OpenWren. Das bringt mehr Zustand
  und überschneidet sich mit dem Menü **Ansicht**.

Bei den übrigen Punkten gibt es jeweils nur einen sinnvollen Weg, siehe unten.

## Entwurf

### 1. Suchoperatoren und Chips (gewählt: A)

- Neue reine Funktion `parseQuery(text)` in `src/search-query.ts`, die eine Struktur
  `{words, phrases, excluded, from, to, subject, folder, tag, status, attachment, olderDays, newerDays}` liefert.
  Dazu kommt `matchesQuery(mail, query, today)` in `views-logic.ts`, das die Struktur nutzt.
  Die bisherige Signatur bleibt erhalten, `today` ist optional.
- Operatoren (Groß- und Kleinschreibung egal, Vergleich mit `toLocaleLowerCase('de')`, Teiltreffer):
  `von:` (Absender), `an:` (Empfänger), `betreff:`, `ordner:` (Ordnername oder -pfad),
  `kategorie:` (Tags), `status:` (Statusspalte, Präfix genügt: `status:wart`),
  `anhang:ja|nein`, `älter:N` / `neuer:N` (Tage seit `received`, auch `aelter:`).
  `"zwei wörter"` ist eine Phrase, `-wort` schließt aus. Ein Operatorwert darf in Anführungszeichen
  stehen: `von:"Max Muster"`.
- Unbekannte Operatoren wie `foo:bar` gelten als normales Wort. Leere Operatoren (`von:`) werden ignoriert.
- Freie Wörter durchsuchen weiter alle Felder wie heute.
- Die Bedeutungssuche (≈) bleibt unverändert. Sie bekommt weiterhin den Text und
  `matchesQuery` als Vorfilter.
- Chip-Zeile unter der Toolbar, nur sichtbar bei nicht leerer Suche: „Mit Anhang“,
  „Älter als 30 Tage“, „Letzte 7 Tage“, „Nur Warten“. Ein Klick setzt den Operator oder
  entfernt ihn wieder (Toggle). Die Chips sind Buttons mit `aria-pressed`.
- Kürzelübersicht und Hilfe nennen die Operatoren. Der Platzhalter lautet „Mails durchsuchen … (z. B. von:müller anhang:ja)“.

### 2. Was ist neu

- `CHANGELOG.md` im Repo-Stamm mit Abschnitten `## 0.2.2` und Zeilen `- …`, auf Deutsch.
  Der erste Eintrag fasst den Stand 0.2.2 zusammen. Der Eintrag für die nächste Version
  nennt diese Arbeit; die Version wird dafür auf 0.2.3 angehoben.
- `src/whats-new.ts` mit `releases(text)` und `whatsNew(current, seen, firstStart)`.
  Die Logik übernimmt OpenWren: Bei der Erstinstallation wird nichts gezeigt; fehlt nur
  die gesehene Version, zeigt es die aktuelle Version.
- Die Version kommt über esbuild `define` aus `package.json` (`__APP_VERSION__`),
  der CHANGELOG wird mit dem `text`-Loader eingebündelt.
- Anzeige: einmal nach einem Update als kleiner `<dialog>` „Neu in 0.2.3“ mit Liste und
  „Verstanden“. Danach wird `outlook-kanban-seen-version` im localStorage gesetzt.
  Erststart heißt hier: Es gibt noch keinen bekannten Board-Schlüssel im localStorage.
- Über die Befehlspalette (Strg+K) ist „Was ist neu“ jederzeit wieder aufrufbar.

### 3. Ablageregeln absichern

- Neue reine Funktion `parseRuleLine(line)` liefert `{match, folder}` oder einen Fehlertext.
  Abgewiesen werden ein leerer Wert nach `domain:` oder `sender:`, ein bloßes `@`,
  `sender:` ohne gültige Adresse (`x@y.z`) und `domain:` ohne Punkt.
- Der Regel-Editor in `src/ai.ts` nutzt sie und meldet „Regel in Zeile N: <Grund>“.
- `ruleForSender` ignoriert eine Regel mit leerem Wert ausdrücklich, auch für alte, schon gespeicherte Regeln.
- Das Python-Board wertet `filing_rules` nicht selbst aus, dort ändert sich nichts.

### 4. CI-Härtung

- Alle `uses:` in `.github/workflows/*.yml` werden auf den Commit-SHA gepinnt, mit `# vN`-Kommentar.
- `.github/dependabot.yml` für `github-actions` (wöchentlich), damit die SHAs aktuell bleiben.
- `.github/workflows/audit.yml`: täglich, bei Lockfile-Änderungen und manuell.
  Jobs: `npm audit --omit=dev --audit-level=high` und `cargo deny check advisories`
  mit `src-tauri/deny.toml`. Der Audit läuft getrennt vom Windows-Build und blockiert ihn nicht.

### 5. Leistungsmessung der Board-Logik

- `scripts/bench.mjs` bündelt wie `scripts/test.mjs` mit esbuild und erzeugt aus festem
  Seed 5.000 und 20.000 synthetische `ViewMail`. Gemessen werden Suche (ein Wort,
  Operatoren), `matchesFocus`/`dueReasons`, `orderCards` und eine Ansichtsfilterung,
  jeweils Median und 95. Perzentil über mehrere Läufe.
- `npm run bench` gibt eine Markdown-Tabelle aus. `docs/BENCHMARKS.md` hält Methode,
  Rechner, Datum und die ersten Zahlen fest. Messungen werden nicht in der CI geprüft,
  weil die Zeiten auf geteilten Runnern schwanken.

### 6. Fehler abfangen und Dokumente

- In `board.ts` werden beim Start `window.addEventListener('error')` und `'unhandledrejection'`
  registriert. Bei einem Fehler zeigt `showToast` „Unerwarteter Fehler: <Meldung>. Das Board läuft weiter.“
  Gleiche Meldungen werden höchstens einmal je 10 s gezeigt, und der Fehler wird zusätzlich
  per `console.error` ausgegeben. Mailinhalte erscheinen nur, wenn sie in der Fehlermeldung selbst stehen.
- Das Neuzeichnen (`render`) fängt Fehler einer einzelnen Karte ab. Die Karte erscheint dann
  als „Karte konnte nicht angezeigt werden“, der Rest des Boards bleibt sichtbar.
- `PRIVACY.md` auf Deutsch: welche Daten lokal liegen (localStorage, Profilordner), dass nichts
  ins Internet geht, die Regel „nur lokale Modelle auf Loopback“ und wie sich Daten exportieren und löschen lassen.
- `SECURITY.md` auf Deutsch: Lücken privat über GitHub Security Advisories melden,
  unterstützt wird nur der Stand „aktuell“.
- Das README verlinkt beide Dateien unter „Weiterlesen“.

## Rahmen

- Keine neuen Laufzeitabhängigkeiten. Tests laufen wie bisher mit `node --test` über `scripts/test.mjs`.
- Bestehende Smoke-Tests (Python) müssen grün bleiben. Für Chips und den Dialog wird je ein Smoke-Test ergänzt oder erweitert.
- Keine absoluten Pfade, `.cmd`-Dateien bleiben unberührt.

## Dem Umsetzer überlassen

Genaue CSS-Gestaltung der Chips (vorhandene Tokens aus `board.css` verwenden), Zahl der
Messläufe, Formulierung der CHANGELOG-Zeilen, Reihenfolge der Umsetzung.
