import {strict as assert} from 'node:assert'
import test from 'node:test'
import {makeMails, runBench} from '../scripts/bench-cases'

test('das Beispielpostfach der Messung ist bei gleichem Seed gleich',()=>{
  const a=makeMails(50),b=makeMails(50)
  assert.equal(a.length,50)
  assert.deepEqual(a,b)
  assert(a.some(m=>m.attachments.length>0)&&a.some(m=>m.attachments.length===0))
})
test('runBench liefert je Größe eine Markdown-Tabelle mit Median und 95. Perzentil',()=>{
  const out=runBench([200],2)
  assert.match(out,/### 200 Mails/)
  assert.match(out,/\| Messung \| Median \(ms\) \| 95\. Perzentil \(ms\) \|/)
  assert.match(out,/\| Suche ein Wort \|/)
  assert.match(out,/\| Gruppieren nach Ordner \|/)
})
