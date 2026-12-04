import assert from 'node:assert/strict'
import test from 'node:test'
import { FEEDBACK, VOTES, SKIPPED_TASKS, NO_MODEL, changeDegree, countDraft, countTasks, countFeedback, currentVote, editRatio, feedbackSummary, filingSource, modelComparisons, oldestDay, qualityReport, useSampleFeedback, vote } from '../src/ai-feedback'
import { localDay } from '../src/views-logic'

function storage(){
  const map=new Map<string,string>()
  Object.defineProperty(globalThis,'localStorage',{configurable:true,value:{
    getItem:(key:string)=>map.get(key)??null,setItem:(key:string,value:string)=>{map.set(key,value)},
  }})
  useSampleFeedback(false)
  return map
}
const daysAgo=(n:number)=>{const d=new Date();d.setDate(d.getDate()-n);return localDay(d)}

test('Rückmeldungen: Zähler je Tag, Funktion und Modell, ohne Mailinhalte',()=>{
  const map=storage()
  countFeedback('ablage:Regel',NO_MODEL,'ok')
  countFeedback('ablage:Regel',NO_MODEL,'ok')
  countFeedback('ablage:Regel',NO_MODEL,'bad')
  countFeedback('aufgaben','qwen3:8b','ok',3)
  countFeedback('aufgaben','qwen3:8b','bad',1,daysAgo(3))
  const stored=JSON.parse(map.get(FEEDBACK)!)
  assert.deepEqual(stored[localDay()],{'ablage:Regel':{'-':{ok:2,bad:1}},aufgaben:{'qwen3:8b':{ok:3}}})
  assert.deepEqual(stored[daysAgo(3)],{aufgaben:{'qwen3:8b':{bad:1}}})
  assert.deepEqual(feedbackSummary(),{'ablage:Regel':{'-':{ok:2,bad:1}},aufgaben:{'qwen3:8b':{ok:3,bad:1}}})
  // Zurücknehmen fällt nicht unter null, leere Einträge verschwinden.
  countFeedback('aufgaben','qwen3:8b','bad',-5,daysAgo(3))
  assert.equal(JSON.parse(map.get(FEEDBACK)!)[daysAgo(3)],undefined)
})

test('Rückmeldungen: höchstens 90 Tage, ungültige Einträge werden verworfen',()=>{
  const map=storage()
  assert.equal(oldestDay('2026-03-01'),'2025-12-02')
  map.set(FEEDBACK,JSON.stringify({[daysAgo(90)]:{alt:{m:{ok:9}}},[daysAgo(89)]:{frist:{m:{ok:1,bad:-2,zahl:'x'}}},
    'kein-datum':{x:{m:{ok:1}}},[localDay()]:{zusammenfassung:{m:'kaputt',n:{bad:1.5}}}}))
  assert.deepEqual(feedbackSummary(),{frist:{m:{ok:1}}})
  countFeedback('frist','m','ok')
  const kept=Object.keys(JSON.parse(map.get(FEEDBACK)!)).sort()
  assert.deepEqual(kept,[daysAgo(89),localDay()])
  // Älter als 90 Tage wird gar nicht erst gezählt.
  countFeedback('frist','m','ok',1,daysAgo(120))
  assert.deepEqual(feedbackSummary(),{frist:{m:{ok:2}}})
})

test('Rückmeldungen: volle oder gesperrte Ablage ist kein Fehler',()=>{
  Object.defineProperty(globalThis,'localStorage',{configurable:true,value:{getItem:()=>{throw Error('gesperrt')},setItem:()=>{throw Error('voll')}}})
  useSampleFeedback(false)
  assert.equal(countFeedback('frist','m','ok'),false)
  assert.deepEqual(feedbackSummary(),{})
})

test('Beispielpostfach zählt nur im Speicher',()=>{
  const map=storage()
  useSampleFeedback(true)
  countFeedback('ablage:Begriff',NO_MODEL,'ok')
  vote('sig','summary','m','bad')
  assert.deepEqual(feedbackSummary(),{'ablage:Begriff':{'-':{ok:1}},zusammenfassung:{m:{bad:1}}})
  assert.equal(map.size,0)
  useSampleFeedback(false)
  assert.deepEqual(feedbackSummary(),{})
})

test('Änderungsgrad eines Antwortentwurfs: unverändert, leicht unter 20 %, sonst stark',()=>{
  const draft='Guten Tag, vielen Dank für Ihre Nachricht. Die Lieferung kommt am Freitag. Viele Grüße'
  assert.equal(editRatio(draft,draft),0)
  assert.equal(changeDegree(draft,'  '+draft.replace(/ /g,'\n')+' '),'unchanged')
  assert.equal(changeDegree(draft,draft.replace('Freitag','Montag')),'light')
  assert.equal(changeDegree(draft,'Hallo Anna, kommt Montag. Gruß'),'strong')
  assert.equal(changeDegree('',''),'unchanged')
  assert.equal(editRatio('a b c d e','a b c d'),0.2)
  assert.equal(changeDegree('a b c d e','a b c d'),'strong')
  storage()
  assert.equal(countDraft('entwurf:14b',draft,draft.replace('Freitag','Montag')),'light')
  countDraft('entwurf:14b',draft,'Ganz anders.')
  assert.deepEqual(feedbackSummary(),{antwortentwurf:{'entwurf:14b':{light:1,ok:1,strong:1,bad:1}}})
})

test('„passt / passt nicht“: eine Stimme je Mail und Feld, erneuter Klick nimmt sie zurück',()=>{
  const map=storage()
  assert.equal(vote('sig-1','summary','qwen3:8b','bad'),'bad')
  assert.equal(currentVote('sig-1','summary'),'bad')
  assert.deepEqual(feedbackSummary(),{zusammenfassung:{'qwen3:8b':{bad:1}}})
  assert.equal(vote('sig-1','summary','qwen3:8b','ok'),'ok')
  assert.deepEqual(feedbackSummary(),{zusammenfassung:{'qwen3:8b':{ok:1}}})
  assert.equal(vote('sig-1','summary','qwen3:8b','ok'),undefined)
  assert.equal(currentVote('sig-1','summary'),undefined)
  assert.deepEqual(feedbackSummary(),{})
  vote('sig-1','deadline','qwen3:8b','ok');vote('sig-2','deadline','qwen3:8b','ok');vote('sig-1','needsReply','qwen3:8b','bad')
  assert.deepEqual(feedbackSummary(),{frist:{'qwen3:8b':{ok:2}},antwort_noetig:{'qwen3:8b':{bad:1}}})
  // Der Merker hält nur Signatur, Feld, Tag und Modell, und höchstens 1.000 Stimmen.
  for(let i=0;i<1100;i++)vote('n'+i,'summary','m','ok')
  const memo=JSON.parse(map.get(VOTES)!)
  assert.equal(Object.keys(memo).length,1000)
  assert.deepEqual(Object.keys(memo['n1099|summary']).sort(),['d','m','v'])
  assert.equal(memo['sig-1|deadline'],undefined)
})

test('Quelle eines Ablagevorschlags aus dem Begründungstext',()=>{
  const cases:[string,string][]=[['Absender-Regel','Regel'],['Domain-Regel','Regel'],['Aus früheren Ablagen gelernt','Bayes'],
    ['Frühere Ablage dieser Unterhaltung','Bayes'],['Bereich aus früheren Ablagen','Bayes'],['Aus früheren Ablagen, ohne hohe Sicherheit','Bayes'],
    ['Bayes und Embeddings · Labor 0.91','Hybrid'],['Lokale Embeddings · Labor 0.91','Embedding'],['KI-Stichwahl · Messgerät','KI-Stichwahl'],
    ['Vorschlag der lokalen KI','KI'],['Begriff aus Ordnername oder Steckbrief · KI nicht verfügbar','Begriff'],['Begriff aus dem Beispielordner','Begriff'],['?','Sonstige']]
  for(const [reason,source] of cases)assert.equal(filingSource(reason),source,reason)
})

test('Aufgaben: später doch übernommene Aufgabe bucht den Fehlgriff um, Rückgängig stellt alles wieder her',()=>{
  const map=storage()
  const first=countTasks('sig','m',['Angebot freigeben'],['Techniker anrufen'])
  assert.deepEqual(feedbackSummary(),{aufgaben:{m:{ok:1,bad:1}}})
  assert.ok(!map.get(SKIPPED_TASKS)!.includes('Techniker'))
  // Noch einmal abgewählt zählt nicht doppelt.
  const again=countTasks('sig','m',[],['Techniker anrufen'])
  assert.deepEqual(feedbackSummary(),{aufgaben:{m:{ok:1,bad:1}}})
  again()
  const later=countTasks('sig','m',['Techniker anrufen'],[])
  assert.deepEqual(feedbackSummary(),{aufgaben:{m:{ok:2}}})
  later()
  assert.deepEqual(feedbackSummary(),{aufgaben:{m:{ok:1,bad:1}}})
  first()
  assert.deepEqual(feedbackSummary(),{})
  assert.deepEqual(JSON.parse(map.get(SKIPPED_TASKS)!),{})
})

test('„passt“: Lässt sich der Merker nicht schreiben, ändert sich auch kein Zähler',()=>{
  const map=storage()
  assert.equal(vote('sig','summary','m','ok'),'ok')
  const real=localStorage.setItem
  Object.defineProperty(globalThis,'localStorage',{configurable:true,value:{getItem:(k:string)=>map.get(k)??null,
    setItem:(k:string,v:string)=>{if(k===VOTES)throw Error('voll');real(k,v)}}})
  assert.equal(vote('sig','summary','m','bad'),'ok')
  assert.equal(currentVote('sig','summary'),'ok')
  assert.deepEqual(feedbackSummary(),{zusammenfassung:{m:{ok:1}}})
})

test('KI-Qualität: Trefferquote der letzten 30 Tage je Funktion und Modell, mit Trend und Hinweis',()=>{
  storage()
  const put=(day:string,fn:string,model:string,ok:number,bad:number)=>countFeedback(fn,model,'ok',ok,day) && countFeedback(fn,model,'bad',bad,day)
  put(daysAgo(0),'ablage:Regel',NO_MODEL,11,9)
  put(daysAgo(29),'ablage:Bayes','bayes',8,2)
  put(daysAgo(30),'ablage:Regel',NO_MODEL,18,2)
  put(daysAgo(40),'vorgang','qwen3:8b',3,1)
  put(daysAgo(60),'ablage:Regel',NO_MODEL,9,1)
  put(daysAgo(0),'antwortentwurf','entwurf:14b',1,0)
  const report=qualityReport()
  const filing=report.rows.find(row=>row.fn==='ablage:Regel'&&row.model===NO_MODEL)
  const bayes=report.rows.find(row=>row.fn==='ablage:Bayes')
  const draft=report.rows.find(row=>row.fn==='antwortentwurf')
  assert.equal(filing?.ok,11)
  assert.equal(filing?.bad,9)
  assert.equal(filing?.rate,0.55)
  assert.equal(filing?.trend,'schlechter')
  assert.equal(bayes?.ok,8)
  assert.equal(bayes?.model,'bayes')
  assert.equal(report.rows.some(row=>row.fn==='vorgang'),false)
  assert.equal(draft?.trend,'')
  assert.ok(report.hints.some(hint=>hint.includes('Ablagevorschläge nur 63 %')&&hint.includes('Steckbriefe')))
  assert.equal(report.hints.some(hint=>hint.startsWith('Antwortentwürfe')),false)
  assert.equal(qualityReport(daysAgo(0)).csv.split('\n')[0],'Funktion;Modell;Treffer;Fehlgriffe;Quote;Trend')
  assert.match(report.csv,/Ablage: Regel;-;11;9;55 %;schlechter/)
  assert.doesNotMatch(report.csv,/Betreff|@/)
  assert.deepEqual(report.comparisons,[])
})

test('Modellvergleich: je Funktion ab zwei Modellen mit genug Bewertungen, beste Quote zuerst, ohne Regeln und Bayes',()=>{
  const row=(fn:string,label:string,model:string,ok:number,bad:number)=>({fn,label,model,ok,bad,rate:ok/(ok+bad),trend:'' as const})
  assert.deepEqual(modelComparisons([
    row('antwort_noetig','Antwort nötig','llama3:8b',11,7),row('antwort_noetig','Antwort nötig','qwen3:8b',28,6),
    row('antwort_noetig','Antwort nötig','klein:1b',2,1),
    row('ablage:Regel','Ablage: Regel',NO_MODEL,9,1),row('ablage:KI','Ablage: KI','qwen3:8b',5,5),
    row('frist','Frist','qwen3:8b',4,0),row('frist','Frist','gemma:9b',4,0),
  ]),['Antwort nötig: qwen3:8b 82 % (34) vor llama3:8b 61 % (18)','Frist: gemma:9b 100 % (4) vor qwen3:8b 100 % (4)'])
})
