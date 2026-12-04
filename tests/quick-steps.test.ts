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
  assert.equal(done.name, 'Erledigt und archivieren')
  assert.equal(wait.name, 'Warten und in 3 Werktagen nachfassen')
  assert.equal(progress.name, 'In Bearbeitung und Wiedervorlage in 2 Werktagen')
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
