# Anregungen aus OpenWren – Umsetzungsplan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Suchoperatoren mit Chips, „Was ist neu“, abgesicherte Ablageregeln, gehärtete CI, Leistungsmessung der Board-Logik, globaler Fehlerhandler sowie PRIVACY.md und SECURITY.md.

**Architecture:** Reine Logik kommt in eigene kleine Module (`search-query.ts`, `whats-new.ts`, `rule-line.ts`) und wird mit `node --test` geprüft. Die Oberfläche hängt sich in `board.ts` und `index.html` ein. Buttons im Werkzeuge-Menü erscheinen automatisch in der Befehlspalette (`shell.ts collectCommands`). Build-Konstanten kommen über esbuild `define`/`loader`.

**Tech Stack:** TypeScript 5.9, esbuild 0.27, node:test, Python/Playwright-Smokes, GitHub Actions (windows-latest, ubuntu-latest), cargo-deny.

**Spec:** `docs/superpowers/specs/2026-12-04-openwren-anregungen-design.md`

## Global Constraints

- Keine neuen Laufzeitabhängigkeiten (`dependencies` in package.json bleibt `fflate`, `yaml`).
- Alle Texte in der Oberfläche und in den Dokumenten auf Deutsch, mit echten Umlauten.
- Keine absoluten Laufwerkspfade in Skripten, Konfiguration oder Doku.
- Tests: `npm test` (node:test über `scripts/test.mjs`), Stil wie `tests/views.test.ts` (`import {strict as assert} from 'node:assert'`, `import test from 'node:test'`).
- Bestehende Tests und Smokes bleiben grün. Die bisherige Signatur `matchesQuery(mail, query)` bleibt gültig.
- Version wird 0.2.3 in `package.json`, `src-tauri/Cargo.toml`, `src-tauri/tauri.conf.json` und in README („Diese Anleitung gilt für Mail-Board 0.2.3.“).
- Commits enden mit `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`. Nur die Dateien der Aufgabe stagen: Der Arbeitsbaum enthält fremde, uncommittete Änderungen, die nicht mit committet werden dürfen.

## Review Focus

- `älter:`/`neuer:` bei Mails ohne `received`: Die Mail passt dann nicht zum Zeitfilter, sie verursacht keinen Absturz und kein NaN-Durchrutschen. Getestet in Task 1.
- Umlaut-Schreibweisen (`älter:` und `aelter:`, Text `Müller` bei Eingabe `von:müller`) passen. Getestet in Task 1.
- Nicht geschlossenes Anführungszeichen (`"halbe phrase`) wird als normale Wörter gelesen. Getestet in Task 1.
- Ein Toast-Sturm bei wiederholtem Fehler, etwa in einer Schleife beim Rendern: dieselbe Meldung höchstens einmal je 10 s. Getestet in Task 6.
- Der „Was ist neu“-Dialog erscheint nicht im Beispielpostfach-Erststart des Smoke-Tests, weil es keinen Board-Schlüssel gibt. Sonst würden alle bestehenden Smokes vom Dialog blockiert. Getestet in Task 3.

---

### Task 1: Suchoperatoren (Logik)

**Files:**
- Create: `src/search-query.ts`
- Modify: `src/views-logic.ts:63-66` (`matchesQuery`)
- Test: `tests/search-query.test.ts`

**Interfaces:**
- Produces:
  ```ts
  export type ParsedQuery = {
    words:string[]; phrases:string[]; excluded:string[]
    from:string[]; to:string[]; subject:string[]; folder:string[]; tag:string[]; status:string[]
    attachment?:boolean; olderDays?:number; newerDays?:number
  }
  export function parseQuery(text:string):ParsedQuery          // alle Werte bereits toLocaleLowerCase('de')
  export function hasOperator(text:string,token:string):boolean // für Chips: exakter Token, z. B. 'anhang:ja'
  export function toggleOperator(text:string,token:string):string // fügt Token an (mit Leerzeichen) oder entfernt ihn, trimmt
  // views-logic.ts
  export function matchesQuery(mail:ViewMail, query:string, today=localDay()):boolean
  ```

- [ ] **Step 1: Failing tests schreiben** in `tests/search-query.test.ts`, Testmail wie in `views.test.ts` plus `recipients:'Max Müller <max@firma.de>'`, `received:'2026-11-16T18:30:00'`, today `'2026-11-23'`:
  - `parseQuery('von:"Labor Braun" -angebot "neue serie" anhang:ja älter:5 foo:bar')` ergibt `from:['labor braun']`, `excluded:['angebot']`, `phrases:['neue serie']`, `attachment:true`, `olderDays:5`, `words:['foo:bar']`.
  - `parseQuery('aelter:3').olderDays===3`; `parseQuery('von:').from` ist `[]`; `parseQuery('"halbe phrase').words` ist `['"halbe','phrase']`.
  - `matchesQuery`: `von:braun` ✓, `von:müller` ✗, `an:müller` ✓, `betreff:preis` ✓, `ordner:einkauf` ✓, `kategorie:wichtig` ✓, `status:wart` ✓, `status:erl` ✗, `anhang:ja` ✓, `anhang:nein` ✗, `älter:5` ✓ (7 Tage), `älter:8` ✗, `neuer:7` ✓, `neuer:6` ✗, `-braun` ✗, `"neue serie"` ✓, `"serie neue"` ✗.
  - `älter:1` und `neuer:100` bei Mail ohne `received` ✗.
  - `toggleOperator('preis','anhang:ja')==='preis anhang:ja'`, zurück mit `toggleOperator('preis anhang:ja','anhang:ja')==='preis'`; `hasOperator('x anhang:ja','anhang:ja')` ist true, `hasOperator('x anhang:jaja','anhang:ja')` ist false.
- [ ] **Step 2:** `npm test` ausführen. Erwartet: FAIL (Modul fehlt).
- [ ] **Step 3: Umsetzen.** Tokenizer: Regex über `(-?)(\w+:)?"([^"]*)"|\S+`, Operatornamen `von an betreff ordner kategorie status anhang älter aelter neuer`. Tage werden über `workdaysSince`-unabhängige Kalendertage aus `received.slice(0,10)` gegen `today` berechnet. `ordner` prüft `folder` und `folderPath`, `an` prüft `recipients`. Freie Wörter, Phrasen und Ausschlüsse arbeiten auf demselben Gesamttext wie heute.
- [ ] **Step 4:** `npm test` ausführen. Erwartet: PASS, auch `tests/views.test.ts`.
- [ ] **Step 5: Commit** `git add src/search-query.ts src/views-logic.ts tests/search-query.test.ts`, Nachricht „Suche: Operatoren von:, an:, betreff:, ordner:, kategorie:, status:, anhang:, älter:, neuer:, Phrasen und Ausschluss“.

### Task 2: Such-Chips und Hinweise

**Files:**
- Modify: `index.html:41-46` (unter `.search-box` ein `<div id="searchChips" class="search-chips" role="toolbar" aria-label="Suchfilter" hidden>`)
- Modify: `src/board.ts` (Suche bei `search.oninput` ~Z. 1303, `render` ~Z. 1028: `matchesQuery(m,search.value)` bleibt, `today` ist Default)
- Modify: `board.css` (Chip-Stil mit vorhandenen Tokens, `[aria-pressed=true]` hervorgehoben)
- Modify: `src/shortcuts.ts:41` (Beschreibung „Suche aufrufen (Operatoren: von:, an:, betreff:, ordner:, kategorie:, status:, anhang:ja, älter:N, neuer:N)“)
- Test: `tests/search-chips-smoke.py` (Muster: `tests/toast-smoke.py`); in `.github/workflows/windows.yml` in die `foreach`-Liste aufnehmen

**Interfaces:**
- Consumes: `hasOperator`, `toggleOperator` aus Task 1.

- [ ] **Step 1: Smoke schreiben.** Beispielpostfach öffnen. `#searchChips` ist hidden. Dann `#search` mit `a` füllen: vier Buttons „Mit Anhang“ (`anhang:ja`), „Älter als 30 Tage“ (`älter:30`), „Letzte 7 Tage“ (`neuer:7`), „Nur Warten“ (`status:warten`) erscheinen. Ein Klick auf „Mit Anhang“ setzt das Suchfeld auf `a anhang:ja` und `aria-pressed="true"`; die Kartenzahl ist ≤ vorher. Ein zweiter Klick setzt das Feld wieder auf `a`. Ein leeres Feld blendet die Chips aus. Platzhalter enthält `von:`.
- [ ] **Step 2:** `npm run build` und `python tests/search-chips-smoke.py` ausführen. Erwartet: FAIL.
- [ ] **Step 3: Umsetzen.** Die Chips werden in `board.ts` einmalig erzeugt. Ein Klick ruft `search.value=toggleOperator(...)` auf, löst `search.dispatchEvent(new Event('input'))` aus und fokussiert wieder das Suchfeld. Bei jedem `input` werden Sichtbarkeit und `aria-pressed` aktualisiert. Platzhalter: „Mails durchsuchen … (z. B. von:müller anhang:ja)“.
- [ ] **Step 4:** Smoke, `tests/shortcuts-smoke.py` und `tests/a11y-smoke.py` ausführen. Erwartet: PASS.
- [ ] **Step 5: Commit** „Suche: Filter-Chips schreiben Operatoren ins Suchfeld“.

### Task 3: Was ist neu

**Files:**
- Create: `CHANGELOG.md` mit Kopf „# Änderungen“, `## 0.2.3` (diese Arbeit, 5–7 Zeilen „- …“) und `## 0.2.2` (Kurzstand: Board, Triage, Vorgänge, lokale KI, Python-Board)
- Create: `src/whats-new.ts` (rein, ohne Import von CHANGELOG)
- Create: `src/whats-new-ui.ts` (importiert `../CHANGELOG.md`, zeigt den Dialog)
- Modify: `build.mjs` (`define:{__APP_VERSION__:JSON.stringify(pkg.version)}`, `loader:{'.md':'text'}`)
- Modify: `src/board.ts` (Start: `initWhatsNew()`)
- Modify: `index.html` (Werkzeuge-Panel: `<button id="whatsNew">Was ist neu</button>`; `<dialog id="whatsNewDialog" aria-labelledby="whatsNewTitle">` mit `<h2 id="whatsNewTitle">`, `<ul>`, Button „Verstanden“)
- Create: `src/globals.d.ts` (`declare const __APP_VERSION__:string`, `declare module '*.md'{const text:string;export default text}`)
- Modify: Versionen in `package.json`, `src-tauri/Cargo.toml`, `src-tauri/tauri.conf.json`, README auf 0.2.3; `package-lock.json` über `npm install --package-lock-only`
- Test: `tests/whats-new.test.ts`; `tests/whats-new-smoke.py` in die Smoke-Liste in `windows.yml`

**Interfaces:**
- Produces:
  ```ts
  export type Release={version:string;changes:string[]}
  export function releases(text:string):Release[]   // '## x.y.z' und folgende '- ' Zeilen; \r\n tolerant
  export function whatsNew(current:string,seen:string|null,firstStart:boolean,log:Release[]):{version:string;changes:string[]}|null
  export const SEEN_KEY='outlook-kanban-seen-version'
  export function initWhatsNew():void               // whats-new-ui.ts
  ```

- [ ] **Step 1: Failing tests** (aus OpenWren übernommen). Log `## 0.2.4 / - c`, `## 0.2.3 / - b`, `## 0.2.2 / - a` mit CRLF:
  - `releases` liefert 3 Einträge, `0.2.3` hat `['b']`.
  - `whatsNew('0.2.3','0.2.3',false,log)` ist `null`; `whatsNew('0.2.3',null,true,log)` ist `null`; `whatsNew('0.2.3',null,false,log)` gibt `{version:'0.2.3',changes:['b']}`; `whatsNew('0.2.4','0.2.2',false,log).changes` ist `['c','b']`; `whatsNew('0.2.3','0.2.2',false,[])` ist `null`; `0.2.10` gilt als neuer als `0.2.9`.
- [ ] **Step 2:** `npm test` ausführen. Erwartet: FAIL.
- [ ] **Step 3: Umsetzen.** `firstStart` = kein localStorage-Schlüssel beginnt mit `outlook-kanban-` außer `SEEN_KEY` (in try/catch, bei Fehler `true`). `initWhatsNew` zeigt den Dialog per `showModal()`, wenn `whatsNew(...)` ein Ergebnis liefert, und setzt `SEEN_KEY` beim Schließen, auch wenn er mit Escape geschlossen wird. Bei `firstStart` wird `SEEN_KEY` sofort gesetzt. Der Button `#whatsNew` öffnet den Dialog immer mit den Einträgen der laufenden Version.
- [ ] **Step 4: Smoke.** In einem frischen Profil erscheint nach dem Öffnen des Beispielpostfachs kein Dialog. Mit vorher gesetztem `localStorage['outlook-kanban-seen-version']='0.2.2'` und einem beliebigen `outlook-kanban-theme` erscheint nach dem Neuladen der Dialog „Neu in 0.2.3“. „Verstanden“ schließt ihn, nach erneutem Laden bleibt er weg. Über Strg+K und „Was ist neu“ öffnet er sich wieder.
- [ ] **Step 5:** `npm test`, `npm run build`, Smoke, `tests/toast-smoke.py` und `tests/startup-smoke.py` ausführen. Erwartet: PASS.
- [ ] **Step 6: Commit** „Was ist neu: CHANGELOG und einmaliger Hinweis nach Updates; Version 0.2.3“.

### Task 4: Ablageregeln absichern

**Files:**
- Create: `src/rule-line.ts`
- Modify: `src/ai.ts:1630-1634` (Editor nutzt `parseRuleLine`), `src/ai.ts:146-150` (`ruleForSender`: leerer `val` → `continue`)
- Test: `tests/rule-line.test.ts`; Ergänzung in `tests/ai.test.ts`, falls `ruleForSender` dort über eine exportierte Funktion erreichbar ist. Sonst `ruleForSender` exportieren.

**Interfaces:**
- Produces: `export function parseRuleLine(line:string,allowed:(folder:string)=>boolean):{match:string;folder:string}|{error:string}`

- [ ] **Step 1: Failing tests.**
  - `parseRuleLine('domain:firma.de → /Projekte/A',()=>true)` ergibt `{match:'domain:firma.de',folder:'/Projekte/A'}`, ebenso mit `->`.
  - Fehler mit genau diesen Texten: `'domain: → /A'` und `'sender: → /A'` ergeben „Wert fehlt“; `'@ → /A'` ergibt „Wert fehlt“; `'domain:firma → /A'` ergibt „Domain braucht einen Punkt“; `'sender:max@ → /A'` ergibt „Absenderadresse unvollständig“; `'domain:a.de → /X'` mit `allowed=()=>false` ergibt „Zielordner unbekannt“; `'nur text'` ergibt „Pfeil → fehlt“.
  - `ruleForSender('x@',folders,[{match:'domain:',folder:'/A'}])` ist `undefined`.
- [ ] **Step 2:** `npm test` ausführen. Erwartet: FAIL.
- [ ] **Step 3: Umsetzen.** Die Art der Regel bestimmt `parseRuleLine` wie `ruleForSender` (`sender:`/`domain:`-Präfix, sonst `@` → sender). Der Editor meldet „Regel in Zeile N: <error>“.
- [ ] **Step 4:** `npm test` ausführen. Erwartet: PASS. Danach `python tests/refine-smoke.py` (nutzt Regeln): PASS.
- [ ] **Step 5: Commit** „Ablageregeln: leere und unvollständige Regeln abweisen und nie anwenden“.

### Task 5: CI-Härtung

**Files:**
- Modify: `.github/workflows/windows.yml` (alle `uses:` auf SHA mit Kommentar)
- Create: `.github/workflows/audit.yml`, `.github/dependabot.yml`, `src-tauri/deny.toml`

Ermittelte SHAs (mit `gh api repos/<r>/commits/<tag> --jq .sha` am 2026-12-04 geprüft):
`actions/checkout@fbc6f3992d24b796d5a048ff273f7fcc4a7b6c09 # v5`,
`actions/setup-node@a0853c24544627f65ddf259abe73b1d18a591444 # v5`,
`actions/setup-python@a26af69be951a213d495a4c3e4e4022e16d87065 # v5`,
`Swatinem/rust-cache@d1527c8f67ef9af357290475d4af4b0fab8f12e0 # v2`,
`actions/upload-artifact@330a01c490aca151604b8cf639adc76d48f6c5d4 # v5`,
`actions/download-artifact@634f93cb2916e3fdff6788551b99b062d0335ce0 # v5`,
`EmbarkStudios/cargo-deny-action@bb119f768ea239e765aeaef5769558d4f21213aa # v2`.

- [ ] **Step 1:** In `windows.yml` ersetzen. Prüfen: `grep -E "uses: [^@]+@v[0-9]" .github/workflows/*.yml` liefert nichts.
- [ ] **Step 2:** `audit.yml` anlegen. Auslöser: `schedule: cron "23 5 * * *"`, `pull_request` mit `paths: [package-lock.json, src-tauri/Cargo.lock, src-tauri/deny.toml]` und `workflow_dispatch`, dazu `permissions: contents: read`. Job `javascript` (ubuntu, checkout, setup-node 22, `npm audit --omit=dev --audit-level=high`) und Job `rust` (cargo-deny-action mit `manifest-path: src-tauri/Cargo.toml`, `command: check advisories`).
- [ ] **Step 3:** `src-tauri/deny.toml` mit `[graph] targets=["x86_64-pc-windows-msvc"]` und `[advisories] version=2`. `dependabot.yml`: `version: 2`, Ökosystem `github-actions`, Verzeichnis `/`, Intervall `weekly`.
- [ ] **Step 4:** Lokal prüfen: `npm audit --omit=dev --audit-level=high` (Ergebnis notieren, nichts blockieren). YAML-Syntax mit `node -e "require('yaml').parse(require('fs').readFileSync(f,'utf8'))"` für alle drei Dateien prüfen: kein Fehler.
- [ ] **Step 5: Commit** „CI: Actions auf Commit-SHA gepinnt, täglicher Abhängigkeits-Audit, Dependabot für Actions“.

### Task 6: Fehler abfangen, Karte mit Platzhalter, PRIVACY.md und SECURITY.md

**Files:**
- Create: `src/error-guard.ts`
- Modify: `src/board.ts` (Start: `installErrorGuard(showToast)`; `makeCard` ~Z. 961: `renderCardContent` in try/catch, im Fehlerfall Text „Karte konnte nicht angezeigt werden“, Klasse `card card-broken`, `console.error`)
- Create: `PRIVACY.md`, `SECURITY.md`; Modify: `README.md` „Weiterlesen“ (+2 Links)
- Test: `tests/error-guard.test.ts`

**Interfaces:**
- Produces:
  ```ts
  export function errorText(reason:unknown):string   // Error→message, string→string, sonst 'Unbekannter Fehler'
  export function createReporter(show:(text:string)=>void,now:()=>number=Date.now):(reason:unknown)=>void
  export function installErrorGuard(show:(text:string)=>void):void
  ```

- [ ] **Step 1: Failing tests.** Mit einer Fake-Uhr gilt: Melden von `new Error('x')` ruft `show('Unerwarteter Fehler: x. Das Board läuft weiter.')` einmal auf. Ein zweites Melden derselben Meldung nach 5 s ruft nichts auf, nach 10.001 ms (Fake-Uhr +10001) wieder einmal. Eine andere Meldung erscheint sofort. Weiter gilt `errorText(42)==='Unbekannter Fehler'` und `errorText('kaputt')==='kaputt'`.
- [ ] **Step 2:** `npm test` ausführen. Erwartet: FAIL.
- [ ] **Step 3: Umsetzen.** `installErrorGuard` registriert `error` (nutzt `event.error ?? event.message`) und `unhandledrejection` (`event.reason`). Beide rufen `console.error` und den Reporter auf.
- [ ] **Step 4: Dokumente.** `PRIVACY.md` behandelt: Daten im Board (localStorage der WebView bzw. des Browsers, Profilordner `.mail-board` des Python-Boards); keine Telemetrie, keine Internetzugriffe der App; Mailinhalte nur an lokale Modelle über Loopback mit nachgewiesenen lokalen Gewichten; Export, Import und Löschen über **Werkzeuge → Lokale Daten und Textbausteine**. `SECURITY.md` behandelt: Meldung privat über „Security → Report a vulnerability“ im GitHub-Repository und keine öffentlichen Issues; unterstützt wird nur das Release „aktuell“; Zuständigkeit der Outlook-Brücke.
- [ ] **Step 5:** `npm test`, `npm run build`, `tests/toast-smoke.py`, `tests/card-layout-smoke.py` ausführen. Erwartet: PASS.
- [ ] **Step 6: Commit** „Fehler abfangen: Toast statt stillem Abbruch, Platzhalter für defekte Karten; Datenschutz und Sicherheitsmeldungen dokumentiert“.

### Task 7: Leistungsmessung

**Files:**
- Create: `scripts/bench.mjs`, `scripts/bench-cases.ts`, `docs/BENCHMARKS.md`
- Modify: `package.json` (`"bench": "node scripts/bench.mjs"`), README „Weiterlesen“ (+1 Link)

**Interfaces:**
- Consumes: `matchesQuery` (Task 1), `matchesFocus`, `orderCards`, `groupCards` aus `views-logic.ts`.
- Produces: `bench-cases.ts` exportiert `export function runBench(sizes:number[],runs:number):string` (Markdown-Tabelle).

- [ ] **Step 1: Umsetzen.** Ein Zufallsgenerator mit festem Seed (mulberry32, Seed 20261204) erzeugt `ViewMail` über 3 Jahre mit 40 Absendern, 25 Ordnern, 4 Status, 20 % mit Anhang und Betreff/Text aus einer festen Wortliste von 300 Wörtern. Gemessen werden: „Suche ein Wort“, „Suche von: + anhang:ja + älter:30“, „Phrase“, „Heute dran (matchesFocus today)“, „Sortieren (orderCards recent)“, „Gruppieren nach Ordner“. Ausgegeben werden Median und 95. Perzentil in ms über `runs` Läufe nach 3 Aufwärmläufen. `bench.mjs` bündelt `bench-cases.ts` wie `scripts/test.mjs` nach `os.tmpdir()`, ruft `runBench([5000,20000],30)` auf und gibt das Ergebnis aus.
- [ ] **Step 2:** `npm run bench` ausführen. Erwartet: zwei Tabellen ohne Fehler, alle Werte > 0.
- [ ] **Step 3:** `docs/BENCHMARKS.md` schreiben: Zweck (nur Board-Logik, nicht Outlook-COM), Methode, Rechner (CPU laut `wmic cpu get name` bzw. `Get-CimInstance Win32_Processor`), Datum, Node-Version, die Tabellen, Hinweis „nicht in der CI, weil geteilte Runner schwanken“ und den Befehl zum Wiederholen. Gibt es einen Messwert über 50 ms, wird er unter „Auffällig“ genannt; behoben wird nichts.
- [ ] **Step 4: Commit** „Leistungsmessung der Board-Logik mit festem Beispielpostfach (npm run bench)“.

### Abschluss

- [ ] `npm test`, `npm run build` und `cargo test --manifest-path src-tauri/Cargo.toml -p mailboard-ollama -p mailboard-args -p mailboard-server-client` ausführen, danach alle in `windows.yml` gelisteten Smokes. Alles PASS, Ausgaben notieren.
- [ ] CHANGELOG `## 0.2.3` mit dem tatsächlich Umgesetzten abgleichen.
