import {strict as assert} from 'node:assert'
import test from 'node:test'
import {parseRuleLine, ruleTarget} from '../src/rule-line'
import {ruleForSender} from '../src/ai'

const any=()=>true
test('gültige Regeln mit → oder ->',()=>{
  assert.deepEqual(parseRuleLine('domain:firma.de → /Projekte/A',any),{match:'domain:firma.de',folder:'/Projekte/A'})
  assert.deepEqual(parseRuleLine('max@firma.de -> /Projekte/A',any),{match:'max@firma.de',folder:'/Projekte/A'})
  assert.deepEqual(parseRuleLine('@firma.de → /A',any),{match:'@firma.de',folder:'/A'})
})
test('unvollständige Regeln werden mit Grund abgewiesen',()=>{
  assert.deepEqual(parseRuleLine('domain: → /A',any),{error:'Wert fehlt'})
  assert.deepEqual(parseRuleLine('sender: → /A',any),{error:'Wert fehlt'})
  assert.deepEqual(parseRuleLine('@ → /A',any),{error:'Wert fehlt'})
  assert.deepEqual(parseRuleLine('domain:firma → /A',any),{error:'Domain braucht einen Punkt'})
  assert.deepEqual(parseRuleLine('sender:max@ → /A',any),{error:'Absenderadresse unvollständig'})
  assert.deepEqual(parseRuleLine('domain:a.de → /X',()=>false),{error:'Zielordner unbekannt'})
  assert.deepEqual(parseRuleLine('nur text',any),{error:'Pfeil → fehlt'})
})
test('ruleTarget bestimmt Art und Wert wie bisher',()=>{
  assert.deepEqual(ruleTarget('Sender:Max@Firma.de'),{kind:'sender',value:'max@firma.de'})
  assert.deepEqual(ruleTarget('@firma.de'),{kind:'domain',value:'firma.de'})
  assert.deepEqual(ruleTarget('firma.de'),{kind:'domain',value:'firma.de'})
})
test('gespeicherte Regeln ohne Wert treffen nie',()=>{
  const folders=[{key:'/A',profile:''}]
  assert.equal(ruleForSender('x@',folders,[{match:'domain:',folder:'/A'}]),undefined)
  assert.equal(ruleForSender('x@',folders,[{match:'@',folder:'/A'}]),undefined)
  assert.equal(ruleForSender('x@firma.de',folders,[{match:'domain:firma.de',folder:'/A'}])?.folder,'/A')
})
