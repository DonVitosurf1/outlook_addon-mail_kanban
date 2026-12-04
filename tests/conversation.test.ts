import assert from 'node:assert/strict'
import test from 'node:test'
import { draftAheadCandidates, isAutomatedMail, settleConversation } from '../src/conversation'

test('Automatische Absender, Abwesenheit und Kalender sind nie eine nötige Antwort', () => {
  assert.equal(settleConversation({sender:'Newsletter <no-reply@news.example>', subject:'Wochenbrief'}, {antwort_noetig:true, gespraech:'antworten'}), 'automatisch')
  assert.equal(settleConversation({sender:'Anna <anna@labor.de>', subject:'Automatische Antwort: Anna'}, {antwort_noetig:true, gespraech:'antworten'}), 'automatisch')
  assert.equal(settleConversation({sender:'Anna <anna@labor.de>', subject:'Besprechung', attachments:['Termin.ics']}, {antwort_noetig:true}), 'automatisch')
  assert.equal(settleConversation({sender:'Anna <anna@labor.de>', subject:'Einladung zum Fest'}, {antwort_noetig:true, gespraech:'antworten'}), 'antworten')
  assert.equal(settleConversation({sender:'Anna <anna@labor.de>', subject:'Kurzer Stand'}, {antwort_noetig:true, gespraech:'kenntnis'}), 'kenntnis')
  assert.equal(settleConversation({sender:'Anna <anna@labor.de>', subject:'Alt'}, {antwort_noetig:true}), 'antworten')
  assert.equal(settleConversation({sender:'Anna <anna@labor.de>', subject:'Alt'}, {antwort_noetig:false}), '')
  assert.equal(isAutomatedMail({sender:'github <notifications@github.com>', subject:'Ping'}), true)
})

test('Hintergrundentwürfe: acht neueste mit Antwortbedarf, höchstens drei, vorbereitete auslassen', () => {
  const row = (id: string, received: string, extra: Record<string, unknown> = {}) => ({id, received, status:'Offen', conversation:'antworten', ...extra})
  const mails = [
    row('alt', '2026-11-01'),
    row('neu', '2026-11-20'),
    row('mitte', '2026-11-10'),
    row('wartet', '2026-11-21', {status:'Warten'}),
    row('maschine', '2026-11-22', {conversation:'automatisch', needsReply:true}),
    row('kenntnis', '2026-11-19', {conversation:'kenntnis'}),
    row('erledigt', '2026-11-18', {status:'Erledigt'}),
    row('gesendet', '2026-11-23', {isSent:true}),
    ...Array.from({length:8}, (_, i) => row('p' + i, '2026-11-' + String(i + 2).padStart(2, '0'))),
  ]
  const id = (mail: {id: string}) => mail.id
  const first = draftAheadCandidates(mails, new Set(), id).map(mail => mail.id)
  assert.equal(first.length, 3)
  assert.deepEqual(first, ['neu', 'mitte', 'p7'])
  assert.deepEqual(draftAheadCandidates(mails, new Set(['neu', 'mitte', 'p7']), id).map(mail => mail.id), ['p6', 'p5', 'p4'])
  const onlyOld = draftAheadCandidates([row('alt', '2026-11-01', {needsReply:true, conversation:''})], new Set(), id)
  assert.deepEqual(onlyOld.map(mail => mail.id), ['alt'])
})
