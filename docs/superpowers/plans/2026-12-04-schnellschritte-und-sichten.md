# Schnellschritte und eigene Sichten — Umsetzungsplan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Schnellschritte laufen als ein Rückgängig-Schritt über die Befehlspalette, und Suchoperatoren lassen sich als eigene Sicht in der Seitenleiste merken.

**Architecture:** Reine Funktionen prüfen Suche, Ketten und gespeicherte Namen. `planning-store` hält beide Listen und trennt das Beispielpostfach vom Profil. `board.ts` filtert mit der neuen Suche und schreibt eine Kette in einem Demo-Schritt oder einem Outlook-`begin`. Die Oberfläche hängt an Werkzeuge, Palette, Suchfeld und `#focusViews`.

**Tech Stack:** TypeScript, `node:test` über `npm test`, vorhandenes DOM in `index.html` / `board.css`, Outlook-Stapel in `LiveBoard`.

**Spec:** `docs/superpowers/specs/2026-12-04-schnellschritte-und-sichten-design.md`

## Global Constraints

- Oberflächentexte deutsch.
- Schlüssel `mailboard-quick-steps-v1` und `mailboard-saved-views-v1`. Im Beispielpostfach nur im Speicher (`useSamplePlanning`). ZIP-Sicherung prüft beide Werte als Listen.
- Freie Wörter bleiben die Und-Suche von `matchesQuery`. Unbekanntes `foo:bar` bleibt ein Suchwort.
- Operatoren nur, wenn „≈ Bedeutung“ aus ist.
- Ketten ohne Datums- oder Textdialog. Archivieren im echten Postfach mit der vorhandenen Bestätigung, im Beispielpostfach ohne Rückfrage.
- Eine Kette ist ein `changeDemo` oder ein `begin`. Strg+Z nimmt sie ganz zurück.
- Werktage überspringen Samstag und Sonntag. Kontrolltage: 2026-11-23 plus 3 Werktage = 2026-11-26, plus 2 = 2026-11-25, 2026-11-27 plus 1 = 2026-11-30.
- Die vier festen Sichten bleiben. Kein neues Farbschema.

## Review Focus

- `foo:bar` darf eine Mail nicht aus der Wortsuche werfen. Test in Task 1.
- `seit:woche` an einem Sonntag beginnt am Montag derselben Woche. Test in Task 1.
- Archivieren verschiebt keine Mail außerhalb des Posteingangs und keine Mail ohne Archivziel. Test in Task 3.
- Leerer oder doppelt vorhandener Sichtname wird abgewiesen. Test in Task 2.
- Bedeutungssuche an lässt `von:` unbearbeitet. Test in Task 1 (`boardFilterUsesOperators`).
- Schritte aus dem Beispielpostfach erscheinen nach der Rückkehr ins Profil nicht. Test in Task 2 und Task 3.

---

### Task 1: Suchoperatoren

**Files:**
- Create: `src/search-query.ts`
- Test: `tests/search-query.test.ts`

**Interfaces:**
- Consumes: `matchesQuery` und `ViewMail` aus `src/views-logic.ts`, `weekStart` aus `src/planning-logic.ts`
- Produces:
  - `export type SearchContext = { today: string; triageAt?: number }`
  - `export function matchesSearch(mail: ViewMail, query: string, context: SearchContext): boolean`
  - `export function boardFilterUsesOperators(semanticActive: boolean): boolean`

- [ ] **Step 1: Write the failing test**

```ts
import {strict as assert} from 'node:assert'
import test from 'node:test'
import {boardFilterUsesOperators, matchesSearch} from '../src/search-query'
import type {ViewMail} from '../src/views-logic'

const today = '2026-11-23' // Montag
const mail: ViewMail = {
  id: 'A', subject: 'Preisangebot', sender: 'Labor Braun', recipients: 'vito@example.test',
  folder: 'Einkauf', folderPath: 'Postfach/Einkauf', body: 'Neue Serie foo:bar',
  tags: ['Wichtig'], attachments: ['Kosten.xlsx'], status: 'Warten',
  received: '2026-11-23T18:30:00', note: 'Rückruf',
}
const ctx = {today, triageAt: Date.parse('2026-11-20T17:40:00')}

test('freie Wörter und unbekannte Doppelpunkte bleiben eine Und-Suche', () => {
  assert.equal(matchesSearch(mail, '', ctx), true)
  assert.equal(matchesSearch(mail, 'preis xlsx', ctx), true)
  assert.equal(matchesSearch(mail, 'foo:bar', ctx), true)
  assert.equal(matchesSearch(mail, 'kein-treffer', ctx), false)
})
test('Feldoperatoren gelten zusammen und unterscheiden Status von Kategorien', () => {
  assert.equal(matchesSearch(mail, 'von:braun an:vito betreff:preis ordner:einkauf kategorie:wichtig status:warten hat:anhang', ctx), true)
  assert.equal(matchesSearch(mail, 'status:offen', ctx), false)
  assert.equal(matchesSearch(mail, 'kategorie:wichtigkeit', ctx), false)
  assert.equal(matchesSearch(mail, 'von:', ctx), false)
  assert.equal(matchesSearch({...mail, attachments: []}, 'hat:anhang', ctx), false)
})
test('seit und bis nutzen heute, die Woche, die Triage und feste Tage', () => {
  assert.equal(matchesSearch(mail, 'seit:heute', ctx), true)
  assert.equal(matchesSearch(mail, 'seit:woche bis:heute', ctx), true)
  assert.equal(matchesSearch(mail, 'seit:2026-11-23', ctx), true)
  assert.equal(matchesSearch({...mail, received: '2026-11-16T09:00:00'}, 'seit:heute', ctx), false)
  assert.equal(matchesSearch(mail, 'seit:triage', ctx), true)
  assert.equal(matchesSearch({...mail, received: '2026-11-16T09:00:00'}, 'seit:triage', {today}), false)
  assert.equal(matchesSearch({...mail, received: undefined}, 'seit:heute', ctx), false)
  assert.equal(matchesSearch({...mail, received: '2026-11-16T09:00:00'}, 'seit:woche', {today: '2026-11-22'}), true)
  assert.equal(matchesSearch({...mail, received: '2026-11-15T09:00:00'}, 'seit:woche', {today: '2026-11-22'}), false)
})
test('Operatoren bleiben aus, solange die Bedeutungssuche an ist', () => {
  assert.equal(boardFilterUsesOperators(false), true)
  assert.equal(boardFilterUsesOperators(true), false)
})
```

- [ ] **Step 2: Run test to verify it fails**

Run: `npm test`

Expected: FAIL, `matchesSearch` ist nicht exportiert. Die übrigen Testdateien bleiben grün.

- [ ] **Step 3: Implement `matchesSearch` and `boardFilterUsesOperators` in `src/search-query.ts`**

`boardFilterUsesOperators` gibt `!semanticActive` zurück. `matchesSearch` teilt die Abfrage an Leerzeichen. Token `hat:anhang` ohne Großschreibung verlangt `attachments.length > 0`. Token `von|an|betreff|ordner|kategorie|status|seit|bis` plus Wert sind Operatoren, der Vergleich ohne Großschreibung. `von` sucht im Absender, `an` in `recipients`, `betreff` im Betreff, `ordner` in `folder` und `folderPath`, jeweils als Teilstring. `kategorie` trifft nur eine ganze Kategorie (`localeCompare` mit `sensitivity: 'base'`). `status` trifft nur den ganzen Status. Leerer Wert trifft nichts. `seit:heute`, `seit:woche` (`weekStart`), `bis:heute` und `seit:triage` werden vor dem Vergleich eingesetzt. Ohne `triageAt` ist `seit:triage` der Vortag von `today` über `addDays`. Andere `seit`/`bis`-Werte müssen `JJJJ-MM-TT` sein, sonst trifft der Operator nichts. Verglichen wird `received` an den ersten 10 Zeichen, beide Grenzen eingeschlossen, fehlendes Datum trifft nicht. Alle übrigen Token bilden die freie Abfrage und gehen an `matchesQuery`. Jeder Operator und die freie Abfrage müssen treffen.

- [ ] **Step 4: Run test to verify it passes**

Run: `npm test`

Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add src/search-query.ts tests/search-query.test.ts
git commit -m "feat: Suchoperatoren für das Board"
```

### Task 2: Eigene Sichten speichern

**Files:**
- Create: `src/saved-views.ts`
- Modify: `src/planning-store.ts`
- Modify: `src/backup.ts` (die Listenprüfung um beide neuen Schlüssel ergänzen, sobald Task 3 den zweiten Schlüssel anlegt; in diesem Task nur `mailboard-saved-views-v1`)
- Test: `tests/saved-views.test.ts`
- Test: `tests/backup.test.ts`

**Interfaces:**
- Consumes: `read`/`write` in `planning-store.ts` (privat), `useSamplePlanning`
- Produces:
  - `export type SavedView = { id: string; name: string; query: string }`
  - `export function rememberView(views: readonly SavedView[], name: string, query: string): {ok: true; views: SavedView[]} | {ok: false; reason: string}`
  - `export function removeView(views: readonly SavedView[], id: string): SavedView[]`
  - `export function loadSavedViews(): SavedView[]`
  - `export function saveSavedViews(views: readonly SavedView[]): boolean`

- [ ] **Step 1: Write the failing test**

```ts
import {strict as assert} from 'node:assert'
import test from 'node:test'
import {rememberView, removeView} from '../src/saved-views'
import {loadSavedViews, saveSavedViews, useSamplePlanning} from '../src/planning-store'

function memoryStorage() {
  const store = new Map<string, string>()
  Object.defineProperty(globalThis, 'localStorage', {configurable: true, value: {
    getItem: (key: string) => store.get(key) ?? null,
    setItem: (key: string, value: string) => { store.set(key, value) },
  }})
}

test('Sicht merken prüft Name und Abfrage und hängt an', () => {
  const first = rememberView([], 'VIP diese Woche', 'von:chef seit:woche')
  assert.equal(first.ok, true)
  if (!first.ok) return
  assert.equal(first.views[0].query, 'von:chef seit:woche')
  assert.equal(rememberView(first.views, '  vip diese woche ', 'von:x').ok, false)
  assert.equal(rememberView(first.views, '', 'von:x').ok, false)
  assert.equal(rememberView(first.views, 'Leer', '   ').ok, false)
  assert.equal(rememberView([], 'Name', 'x'.repeat(201)).ok, false)
  assert.equal(removeView(first.views, first.views[0].id).length, 0)
})
test('Beispielpostfach behält Sichten für sich', () => {
  memoryStorage()
  useSamplePlanning(false)
  saveSavedViews([])
  useSamplePlanning(true)
  const saved = rememberView([], 'Nur Demo', 'status:warten')
  assert.equal(saved.ok, true)
  if (!saved.ok) return
  assert.equal(saveSavedViews(saved.views), true)
  assert.equal(loadSavedViews().length, 1)
  useSamplePlanning(false)
  assert.equal(loadSavedViews().length, 0)
  useSamplePlanning(false)
})
```

In `tests/backup.test.ts` einen Fall ergänzen: `parseBackup(archive({'mailboard-saved-views-v1': '{}'}))` wirft.

- [ ] **Step 2: Run test to verify it fails**

Expected: FAIL, Module oder Funktionen fehlen. Der Backup-Fall schlägt fehl, solange ein Objekt noch als gültige Liste durchgeht.

- [ ] **Step 3: Implement storage and validation**

`rememberView` lehnt ab: leerer Name, Name über 40 Zeichen, Abfrage leer oder über 200 Zeichen, 20 vorhandene Sichten, Name gleich einem vorhandenen ohne Großschreibung. Sonst neue Sicht mit `newId()` aus `planning-store` und der getrimmten Abfrage. `removeView` filtert die Id. `loadSavedViews` liest die Liste und lässt Einträge ohne string-Felder weg, gekürzt auf die Grenzen. `saveSavedViews` schreibt nur normalisierte Einträge. `parseBackup` prüft `mailboard-saved-views-v1` in derselben Schleife wie `mailboard-routines-v1`.

- [ ] **Step 4: Run test to verify it passes**

Expected: PASS für `saved-views.test.ts` und den neuen Backup-Fall.

- [ ] **Step 5: Commit**

```bash
git add src/saved-views.ts src/planning-store.ts src/backup.ts tests/saved-views.test.ts tests/backup.test.ts
git commit -m "feat: eigene Sichten lokal merken"
```

### Task 3: Schnellschritte zusammensetzen

**Files:**
- Create: `src/quick-steps.ts`
- Modify: `src/planning-store.ts`
- Modify: `src/backup.ts` (zweiter Listenschlüssel)
- Test: `tests/quick-steps.test.ts`

**Interfaces:**
- Consumes: `addDays`, `isoWeekday` aus `src/planning-logic.ts`, `newId`, `useSamplePlanning`
- Produces:
  - `export type StepAction = {type:'status'; value:'Offen'|'In Bearbeitung'|'Warten'|'Erledigt'} | {type:'archive'} | {type:'focus'; on:boolean} | {type:'followUp'; workdays:number} | {type:'snooze'; workdays:number} | {type:'note'; text:string}`
  - `export type QuickStep = {id:string; name:string; actions:StepAction[]}`
  - `export type MailPatch = { status?: StepAction extends {type:'status'} ? StepAction['value'] : never; followUp?: string; snoozeUntil?: string; note?: string; focus?: boolean; archive?: boolean }`
  - `export function defaultQuickSteps(): QuickStep[]`
  - `export function addWorkdays(day: string, workdays: number): string`
  - `export function compileQuickStep(step: QuickStep, today: string): MailPatch`
  - `export function applyPatch<T extends {status:string; folder:string; tags:string[]; followUp?:string; snoozeUntil?:string; note?:string}>(mail: T, patch: MailPatch, options: {inInbox:boolean; archiveFolder?:string; focusTag:string}): T`
  - `export function archiveSkipReason(patch: MailPatch, options: {inInbox:boolean; archiveFolder?:string}): string | undefined`
  - `export function quickStepCommandLabel(name: string): string`
  - `export function loadQuickSteps(): QuickStep[]` und `saveQuickSteps(steps: readonly QuickStep[]): boolean` in `planning-store.ts`
  - `export function quickStepProblem(steps: readonly QuickStep[], draft: {name:string; actions: StepAction[]}, ignoreId?: string): string | undefined`

`MailPatch.status` ist `'Offen' | 'In Bearbeitung' | 'Warten' | 'Erledigt'`.

- [ ] **Step 1: Write the failing test**

```ts
import {strict as assert} from 'node:assert'
import test from 'node:test'
import {addWorkdays, applyPatch, archiveSkipReason, compileQuickStep, defaultQuickSteps, quickStepCommandLabel} from '../src/quick-steps'
import {loadQuickSteps, saveQuickSteps, useSamplePlanning} from '../src/planning-store'

function memoryStorage() {
  const store = new Map<string, string>()
  Object.defineProperty(globalThis, 'localStorage', {configurable: true, value: {
    getItem: (key: string) => store.get(key) ?? null,
    setItem: (key: string, value: string) => { store.set(key, value) },
  }})
}

const mail = {id:'A', status:'Offen', folder:'Posteingang', tags:[] as string[], followUp:undefined as string|undefined, snoozeUntil:undefined as string|undefined, note:undefined as string|undefined}

test('Werktage springen über das Wochenende', () => {
  assert.equal(addWorkdays('2026-11-23', 3), '2026-11-26')
  assert.equal(addWorkdays('2026-11-23', 2), '2026-11-25')
  assert.equal(addWorkdays('2026-11-27', 1), '2026-11-30')
  assert.equal(addWorkdays('2026-11-23', 0), '2026-11-23')
})
test('die drei Schritte setzen Status, Archiv, Nachfassen und Wiedervorlage', () => {
  const [done, wait, progress] = defaultQuickSteps()
  assert.deepEqual(compileQuickStep(done, '2026-11-23'), {status:'Erledigt', archive:true})
  assert.deepEqual(compileQuickStep(wait, '2026-11-23'), {status:'Warten', followUp:'2026-11-26'})
  assert.deepEqual(compileQuickStep(progress, '2026-11-23'), {status:'In Bearbeitung', snoozeUntil:'2026-11-25'})
  const archived = applyPatch(mail, compileQuickStep(done, '2026-11-23'), {inInbox:true, archiveFolder:'Archiv', focusTag:'Fokus'})
  assert.equal(archived.status, 'Erledigt')
  assert.equal(archived.folder, 'Archiv')
  const stays = applyPatch(mail, compileQuickStep(done, '2026-11-23'), {inInbox:false, archiveFolder:'Archiv', focusTag:'Fokus'})
  assert.equal(stays.folder, 'Posteingang')
  const noArchive = applyPatch(mail, compileQuickStep(done, '2026-11-23'), {inInbox:true, focusTag:'Fokus'})
  assert.equal(noArchive.folder, 'Posteingang')
  assert.equal(noArchive.status, 'Erledigt')
})
test('Nachfassen ohne Status setzt Warten, Fokus schreibt die Kategorie einmal', () => {
  const patch = compileQuickStep({id:'x', name:'Nur nachfassen', actions:[{type:'followUp', workdays:3}]}, '2026-11-23')
  assert.equal(patch.status, 'Warten')
  assert.equal(patch.followUp, '2026-11-26')
  const focused = applyPatch({...mail, tags:['Fokus']}, {focus:true}, {inInbox:true, focusTag:'Fokus'})
  assert.deepEqual(focused.tags, ['Fokus'])
  const last = compileQuickStep({id:'y', name:'Doppelt', actions:[{type:'status', value:'Offen'}, {type:'status', value:'Erledigt'}]}, '2026-11-23')
  assert.equal(last.status, 'Erledigt')
  assert.equal(archiveSkipReason({archive:true}, {inInbox:true}), 'Nicht archiviert, kein Archivziel.')
  assert.equal(archiveSkipReason({archive:true}, {inInbox:true, archiveFolder:'Archiv'}), undefined)
  assert.equal(quickStepCommandLabel('Erledigt und archivieren'), 'Schnellschritt · Erledigt und archivieren')
})
test('Beispielpostfach behält Schnellschritte für sich', () => {
  memoryStorage()
  useSamplePlanning(false)
  assert.equal(loadQuickSteps().length, 3)
  useSamplePlanning(true)
  saveQuickSteps([])
  assert.equal(loadQuickSteps().length, 0)
  useSamplePlanning(false)
  assert.equal(loadQuickSteps().length, 3)
})
```

Backup-Fall: `parseBackup(archive({'mailboard-quick-steps-v1':'{}'}))` wirft.

- [ ] **Step 2: Run test to verify it fails**

Expected: FAIL, `addWorkdays` fehlt.

- [ ] **Step 3: Implement compile, apply and storage**

`defaultQuickSteps` liefert die drei Namen und Aktionen aus dem Entwurf, Ids `done-archive`, `wait-follow`, `progress-snooze`. `addWorkdays` zählt nur Montag bis Freitag und klemmt die Zahl auf 0..30. `compileQuickStep` geht die Aktionen der Reihe nach, die letzte belegt dasselbe Feld. `followUp` und `snooze` speichern `addWorkdays(today, workdays)`. Fehlt eine Statusaktion und kommt `followUp` vor, ist der Status `Warten`. `archive: true`, sobald eine Archivaktion vorkommt. `applyPatch` kopiert die Mail, setzt die Felder des Patches, hängt `focusTag` an oder entfernt sie, und setzt `folder` nur bei `archive && inInbox && archiveFolder`. `loadQuickSteps` gibt die drei Standardschritte zurück, wenn der Schlüssel fehlt, und die normalisierte Liste, wenn er da ist, auch wenn sie leer ist. Normalisieren: Name bis 60 Zeichen, höchstens 6 gültige Aktionen, Werktage 1..30, Notiz getrimmt bis 200 Zeichen, unbekannte Aktionen weg, Schritt ohne Aktion weg, höchstens 20. `quickStepProblem` meldet leeren Namen, doppelten Namen und eine leere Aktionsliste. Backup-Schleife um `mailboard-quick-steps-v1` erweitern.

- [ ] **Step 4: Run test to verify it passes**

Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add src/quick-steps.ts src/planning-store.ts src/backup.ts tests/quick-steps.test.ts tests/backup.test.ts
git commit -m "feat: Schnellschritte als eine Änderung zusammensetzen"
```

### Task 4: Suche, Seitenleiste und Palette anschließen

**Files:**
- Modify: `index.html` (Knopf `#saveView` im Suchfeld, Knopf `#quickStepsOpen` unter Werkzeuge, Dialog `#quickStepsDialog`)
- Modify: `src/board.ts` (Filter, einen Demo-Schritt, einen Outlook-Stapel, Editor öffnen)
- Modify: `src/views.ts` (gespeicherte Sichten unter `#focusViews`, Paletteinträge)
- Modify: `board.css` nur, wenn der Entfernen-Knopf neben dem Sichtnamen sonst keine Zeile bildet
- Test: die Tests aus Task 1–3 bleiben die Fachprüfung. Zusätzlich in `tests/search-query.test.ts` nichts Neues. Die Einbindung prüft `npm test` und ein gezielter Blick, dass `board.ts` bei ausgeschalteter Bedeutungssuche `matchesSearch` mit `localDay()` und `lastTriage(isLive())` aufruft.

**Interfaces:**
- Consumes: `matchesSearch`, `boardFilterUsesOperators`, `loadSavedViews`, `saveSavedViews`, `rememberView`, `removeView`, `loadQuickSteps`, `saveQuickSteps`, `compileQuickStep`, `applyPatch`, `quickStepProblem`, `defaultQuickSteps`, `ask` aus `data-settings.ts`, `lastTriage`
- Produces: keine neue Export-Schnittstelle. Paletteintrag `Schnellschritt · ` plus Name. Toast ohne Auswahl: `Zuerst eine Karte auswählen.`

- [ ] **Step 1: Write the failing test**

Die Fachfälle stehen in Task 1–3. Für die Einbindung einen Fall in `tests/structure.test.ts` nur dann ergänzen, wenn diese Datei Pflicht-Ids aus `index.html` liest und die neuen Ids sonst durchrutschen. Sonst ist der fehlschlagende Nachweis dieser Task der Build, sobald `board.ts` `matchesSearch` aufruft und der Import fehlt. Diesen Aufruf zuerst einsetzen, ohne den Import.

- [ ] **Step 2: Run test to verify it fails**

Run: `npm run build`

Expected: FAIL, TypeScript kennt `matchesSearch` in `board.ts` nicht.

- [ ] **Step 3: Implement the wiring**

In `board.ts` die Zeile mit `matchesQuery(m, search.value)` so lassen, wenn `semantic?.active()` wahr ist. Sonst `matchesSearch(m, search.value, {today: localDay(), triageAt: lastTriage(isLive())})`. `boardFilterUsesOperators` entscheidet diese Verzweigung.

`#saveView` ist sichtbar, wenn das Suchfeld nicht leer ist und die Bedeutungssuche aus ist. Klick fragt mit einem kleinen Dialog nach dem Namen (ein Textfeld, Speichern, Abbrechen; `ask` kann nur ja/nein). `rememberView` speichert, ein Fehler steht in der Meldungszeile. `#focusViews` behält die vier Knöpfe und hängt dahinter je Sicht einen Knopf mit dem Namen und einen Knopf `Sicht entfernen` mit `aria-label` aus Name plus ` entfernen`. Entfernen nutzt `ask`. Klick auf den Namen setzt `#search` auf `query` und zeichnet neu, ohne `focus` zu ändern.

`#quickStepsOpen` öffnet `#quickStepsDialog`: Liste der Schritte, Namensfeld, Aktionszeilen mit Typ und bei Nachfassen, Wiedervorlage oder Notiz dem passenden Wert, Knöpfe Neu, Speichern, Löschen, Schließen. Speichern läuft über `quickStepProblem` und `saveQuickSteps`. Die Palette hört `board-commands` und hängt `Schnellschritt · ` plus Name an. Ohne markierte Karte der Toast. Mit Auswahl `compileQuickStep` und `applyPatch` je Karte. Beispielpostfach: ein `changeDemo` für alle markierten Karten. Outlook: eine Bestätigung, wenn `archive` gesetzt ist, mindestens eine Mail im Posteingang liegt und ein Archivziel existiert; danach ein `writeBatch` und ein `begin`. Status über `service.status`, Datumsfelder und Notiz über `service.field`, Fokus über `service.tags`, Archiv über `service.move` auf dasselbe `begin`. Fehlt das Archivziel, die übrigen Felder trotzdem schreiben und im Toast sagen, dass nicht archiviert wurde. `useSamplePlanning` bleibt der einzige Schalter für beide Listen.

- [ ] **Step 4: Run test to verify it passes**

Run: `npm test` und `npm run build`

Expected: PASS. TypeScript ohne Fehler in den neuen Dateien.

- [ ] **Step 5: Commit**

```bash
git add index.html board.css src/board.ts src/views.ts src/search-query.ts src/saved-views.ts src/quick-steps.ts src/planning-store.ts src/backup.ts tests/search-query.test.ts tests/saved-views.test.ts tests/quick-steps.test.ts tests/backup.test.ts
git commit -m "feat: Schnellschritte und eigene Sichten im Board"
```

Die letzte Zeile nur, wenn Task 4 Dateien aus Task 1–3 noch uncommittet zusammenführt. Sonst nur die in Task 4 geänderten Dateien.
