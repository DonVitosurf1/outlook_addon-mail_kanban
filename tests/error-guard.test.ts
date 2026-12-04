import {strict as assert} from 'node:assert'
import test from 'node:test'
import {createReporter, errorText} from '../src/error-guard'

test('errorText liest Fehler, Texte und Unbekanntes',()=>{
  assert.equal(errorText(new Error('x')),'x')
  assert.equal(errorText('kaputt'),'kaputt')
  assert.equal(errorText(42),'Unbekannter Fehler')
})
test('dieselbe Meldung höchstens einmal je 10 Sekunden, andere sofort',()=>{
  let now=1_000_000
  const shown:string[]=[]
  const report=createReporter(text=>shown.push(text),()=>now)
  report(new Error('x'))
  assert.deepEqual(shown,['Unerwarteter Fehler: x. Das Board läuft weiter.'])
  now+=5000;report(new Error('x'))
  assert.equal(shown.length,1)
  report(new Error('y'))
  assert.equal(shown.length,2)
  now+=5001;report(new Error('x'))
  assert.equal(shown.length,3)
})
