/**
 * Leistungsmessung der Board-Logik (npm run bench). Gemessen wird nur die Rechenarbeit im Board,
 * nicht der Zugriff auf Outlook. Das Beispielpostfach entsteht aus einem festen Seed, jede Messung sieht dieselben Mails.
 */
import {groupCards, matchesFocus, orderCards, type ViewMail} from '../src/views-logic'
import {matchesSearch} from '../src/search-query'

const SEED=20261204
const TODAY='2026-12-04'
const STATUS=['Offen','In Bearbeitung','Warten','Erledigt']

/** mulberry32: kleiner, reproduzierbarer Zufallsgenerator. */
function random(seed:number){
  return ()=>{
    seed|=0;seed=seed+0x6D2B79F5|0
    let t=Math.imul(seed^seed>>>15,1|seed)
    t=t+Math.imul(t^t>>>7,61|t)^t
    return ((t^t>>>14)>>>0)/4294967296
  }
}

const WORDS=Array.from({length:300},(_,i)=>['angebot','rechnung','termin','projekt','labor','serie','prüfung','bericht','lieferung','vertrag'][i%10]+(i<10?'':String(i)))

export function makeMails(count:number,seed=SEED):ViewMail[]{
  const r=random(seed),pick=<T>(list:readonly T[])=>list[Math.floor(r()*list.length)]
  const text=(n:number)=>Array.from({length:n},()=>pick(WORDS)).join(' ')
  const start=Date.parse(TODAY+'T00:00:00Z')
  return Array.from({length:count},(_,i)=>{
    const received=new Date(start-Math.floor(r()*3*365*86400000)).toISOString().slice(0,19)
    const sender='Absender '+Math.floor(r()*40)
    return {id:'B'+i,sender,subject:text(5),body:text(120),folder:'Ordner '+Math.floor(r()*25),status:pick(STATUS),
      tags:r()<0.15?['Fokus']:[],attachments:r()<0.2?['Anlage.pdf']:[],received,recipients:'Ich <ich@firma.de>'}
  })
}

function measure(runs:number,work:()=>unknown){
  for(let i=0;i<3;i++)work()
  const times:number[]=[]
  for(let i=0;i<runs;i++){const t=performance.now();work();times.push(performance.now()-t)}
  times.sort((a,b)=>a-b)
  const at=(q:number)=>times[Math.min(times.length-1,Math.ceil(q*times.length)-1)]
  return {median:at(0.5),p95:at(0.95)}
}

export function runBench(sizes:number[],runs:number):string{
  const out:string[]=[]
  for(const size of sizes){
    const mails=makeMails(size)
    const cases:[string,()=>unknown][]=[
      ['Suche ein Wort',()=>mails.filter(m=>matchesSearch(m,'rechnung42',{today:TODAY}))],
      ['Suche von: + hat:anhang + älter:30',()=>mails.filter(m=>matchesSearch(m,'von:"absender 7" hat:anhang älter:30',{today:TODAY}))],
      ['Phrase',()=>mails.filter(m=>matchesSearch(m,'"angebot rechnung"',{today:TODAY}))],
      ['Heute dran',()=>mails.filter(m=>matchesFocus(m,'today',TODAY))],
      ['Sortieren (neueste zuerst)',()=>orderCards(mails,'recent')],
      ['Gruppieren nach Ordner',()=>groupCards(mails,'folder')],
    ]
    out.push(`### ${size} Mails`,'','| Messung | Median (ms) | 95. Perzentil (ms) |','|---|---:|---:|')
    for(const [name,work] of cases){const {median,p95}=measure(runs,work);out.push(`| ${name} | ${median.toFixed(2)} | ${p95.toFixed(2)} |`)}
    out.push('')
  }
  return out.join('\n')
}
