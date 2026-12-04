import {strict as assert} from 'node:assert'
import test from 'node:test'
import {boardFilterUsesOperators, hasOperator, matchesSearch, toggleOperator} from '../src/search-query'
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
test('status:In Bearbeitung trifft den Status mit Leerzeichen', () => {
  const progress = {...mail, status: 'In Bearbeitung'}
  assert.equal(matchesSearch(progress, 'status:In Bearbeitung', ctx), true)
  assert.equal(matchesSearch(progress, 'status:in bearbeitung von:braun', ctx), true)
  assert.equal(matchesSearch(mail, 'status:In Bearbeitung', ctx), false)
  assert.equal(matchesSearch(progress, 'status:In', ctx), false)
})
test('Operatoren bleiben aus, solange die Bedeutungssuche an ist', () => {
  assert.equal(boardFilterUsesOperators(false), true)
  assert.equal(boardFilterUsesOperators(true), false)
})

// Vereint mit den Operatoren aus der OpenWren-Analyse: Phrasen, Ausschluss, anhang:, älter:/neuer:.
const older = {...mail, received: '2026-11-16T09:00:00'} // 7 Tage vor today
test('Phrasen in Anführungszeichen und Ausschluss mit Minus', () => {
  assert.equal(matchesSearch(mail, '"neue serie"', ctx), true)
  assert.equal(matchesSearch(mail, '"serie neue"', ctx), false)
  assert.equal(matchesSearch(mail, '-braun', ctx), false)
  assert.equal(matchesSearch(mail, '-meier preis', ctx), true)
  assert.equal(matchesSearch(mail, '-"neue serie"', ctx), false)
  assert.equal(matchesSearch(mail, 'von:"Labor Braun"', ctx), true)
  assert.equal(matchesSearch({...mail, status: 'In Bearbeitung'}, 'status:"in bearbeitung"', ctx), true)
})
test('offenes Anführungszeichen zählt als normale Wörter', () => {
  assert.equal(matchesSearch(mail, '"neue serie', ctx), true)
  assert.equal(matchesSearch(mail, 'serie"', ctx), true)
})
test('anhang:ja und anhang:nein neben hat:anhang', () => {
  assert.equal(matchesSearch(mail, 'anhang:ja', ctx), true)
  assert.equal(matchesSearch(mail, 'anhang:nein', ctx), false)
  assert.equal(matchesSearch({...mail, attachments: []}, 'anhang:nein', ctx), true)
  assert.equal(matchesSearch(mail, 'anhang:vielleicht', ctx), false) // bleibt ein freies Wort
})
test('älter: und neuer: zählen Kalendertage seit Eingang', () => {
  assert.equal(matchesSearch(older, 'älter:5', ctx), true)
  assert.equal(matchesSearch(older, 'aelter:5', ctx), true)
  assert.equal(matchesSearch(older, 'älter:8', ctx), false)
  assert.equal(matchesSearch(older, 'neuer:7', ctx), true)
  assert.equal(matchesSearch(older, 'neuer:6', ctx), false)
  assert.equal(matchesSearch({...mail, received: undefined}, 'älter:1', ctx), false)
  assert.equal(matchesSearch({...mail, received: undefined}, 'neuer:100', ctx), false)
})
test('Chips erkennen und schalten Operatoren ohne Rücksicht auf Groß- und Kleinschreibung', () => {
  assert.equal(toggleOperator('preis', 'hat:anhang'), 'preis hat:anhang')
  assert.equal(toggleOperator('preis HAT:Anhang', 'hat:anhang'), 'preis')
  assert.equal(toggleOperator('', 'neuer:7'), 'neuer:7')
  assert.equal(hasOperator('x Status:Warten', 'status:warten'), true)
  assert.equal(hasOperator('x hat:anhangs', 'hat:anhang'), false)
})
