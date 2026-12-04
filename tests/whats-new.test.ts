import {strict as assert} from 'node:assert'
import test from 'node:test'
import {releases, whatsNew} from '../src/whats-new'

const log=releases('# Änderungen\r\n\r\n## 0.2.4\r\n- c\r\n\r\n## 0.2.3\r\n- b\r\n\r\n## 0.2.2\r\n- a\r\n')

test('releases liest Versionen und Zeilen, auch mit CRLF',()=>{
  assert.deepEqual(log.map(r=>r.version),['0.2.4','0.2.3','0.2.2'])
  assert.deepEqual(log[1].changes,['b'])
})
test('whatsNew zeigt nichts bei gleicher Version oder Erstinstallation',()=>{
  assert.equal(whatsNew('0.2.3','0.2.3',false,log),null)
  assert.equal(whatsNew('0.2.3',null,true,log),null)
})
test('whatsNew ohne gesehene Version nennt nur die laufende',()=>{
  assert.deepEqual(whatsNew('0.2.3',null,false,log),{version:'0.2.3',changes:['b']})
})
test('whatsNew sammelt alle Versionen seit der gesehenen, neueste zuerst',()=>{
  assert.deepEqual(whatsNew('0.2.4','0.2.2',false,log)?.changes,['c','b'])
  assert.equal(whatsNew('0.2.3','0.2.2',false,[]),null)
})
test('Versionen werden numerisch verglichen',()=>{
  const numeric=releases('## 0.2.10\n- zehn\n## 0.2.9\n- neun\n')
  assert.deepEqual(whatsNew('0.2.10','0.2.9',false,numeric)?.changes,['zehn'])
})
