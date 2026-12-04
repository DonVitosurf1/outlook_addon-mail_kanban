import test from 'node:test'
import assert from 'node:assert/strict'
import {caseSources,checkedClaims} from '../src/case-question'
import type {ViewMail} from '../src/views-logic'

const mail=(id:string,body:string,received:string):ViewMail=>({id,body,received,subject:'Bestellung',folder:'',sender:'Anna',status:'Offen',tags:[],attachments:[]})
test('Liefertermin am Ende einer langen Mail bleibt mit vorläufiger und bestätigter Aussage überprüfbar',()=>{
  const question='Wann ist der Liefertermin?'
  const first='Voraussichtlich Donnerstag.',last='Liefertermin Freitag bestätigt.'
  const sources=caseSources([mail('a',first,'2026-12-01'),mail('b','Der Status. '+ 'Einleitung. '.repeat(250)+last,'2026-12-02')],question)
  assert.ok(sources[0].text.includes(last))
  const claim=(sourceId:string,quote:string)=>({text:quote,evidence:[{sourceId,quote}]})
  const valid=[claim('b',last),claim('a',first)]
  assert.deepEqual(checkedClaims({claims:[...valid,claim('a',last),claim('fehlt',first)]},sources),valid)
})
