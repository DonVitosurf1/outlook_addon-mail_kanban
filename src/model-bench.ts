import demo from './demo.json'

/**
 * Sechs Mails aus dem Beispielpostfach mit Sollwerten (A2). Keine echten Mails.
 * `reply`: Antwort nötig. `deadline`: belegte Frist bei Eingang am Montag, 23.11.2026, sonst null.
 * `folder`: passender Ordner aus BENCH_FOLDERS.
 */
const EXPECTED: Record<string, {reply:boolean; deadline:string|null; folder:string}> = {
  DEMO0000: {reply:false, deadline:null, folder:'/Labor/Einkauf'},
  DEMO0001: {reply:true, deadline:null, folder:'/Organisation'},
  DEMO0003: {reply:false, deadline:null, folder:'/IT'},
  DEMO0004: {reply:true, deadline:null, folder:'/Labor/Einkauf'},
  DEMO0005: {reply:true, deadline:'2026-11-27', folder:'/Organisation'},
  DEMO0006: {reply:false, deadline:null, folder:'/Labor/Einkauf'},
}

/** Eingang aller Testmails, ein Montag. „bis Freitag“ ergibt so den 27.11.2026. */
export const BENCH_RECEIVED = '2026-11-23T09:00:00'
/** Feste Ordner mit Steckbrief für die Ablageprüfung, unabhängig vom eigenen Postfach. */
export const BENCH_FOLDERS = [
  {key:'/Labor/Einkauf', profile:'Angebote, Bestellungen und Lieferungen von Labormaterial'},
  {key:'/Organisation', profile:'Raumplanung, Besprechungen und Protokolle'},
  {key:'/IT', profile:'Server, Wartung und Störungen'},
]

export type BenchMail = {subject:string; sender:string; body:string; reply:boolean; deadline:string|null; folder:string}
/** `hit`: Antwort nötig stimmt. `deadline`/`folder`: Frist bzw. Ordner stimmen (fehlen bei älteren Aufrufern). */
export type BenchRow = {valid:boolean; hit:boolean; deadline?:boolean; folder?:boolean; seconds:number}

export const BENCH: BenchMail[] = Object.entries(EXPECTED).map(([id, want]) => {
  const mail = demo.find(row => row.id===id)
  if (!mail) throw new Error('Beispielmail fehlt: '+id)
  return {subject:mail.subject, sender:mail.sender, body:mail.body, ...want}
})

/** Bewertet eine Antwort des Modells für eine Testmail. */
export function benchRow(mail: BenchMail, result: unknown, seconds: number): BenchRow {
  const r = (result && typeof result==='object' ? result : {}) as Record<string, unknown>
  const valid = typeof r.zusammenfassung==='string' && r.zusammenfassung.trim().length>0 && typeof r.antwort_noetig==='boolean'
  const deadline = typeof r.frist==='string' ? r.frist.slice(0, 10) : null
  return {valid, hit:valid && r.antwort_noetig===mail.reply, deadline:valid && deadline===mail.deadline,
    folder:valid && r.ordner===mail.folder, seconds}
}

export function benchGrade(rows: BenchRow[]): string {
  const total = rows.length
  const count = (pick: (row: BenchRow) => boolean|undefined) => rows.filter(pick).length
  const hits = count(row => row.hit)
  const valid = count(row => row.valid)
  const detailed = rows.some(row => row.deadline!==undefined || row.folder!==undefined)
  const deadlines = count(row => row.deadline), folders = count(row => row.folder)
  const checks = detailed ? total*3 : total
  const correct = detailed ? hits+deadlines+folders : hits
  const seconds = total ? rows.reduce((sum, row) => sum+row.seconds, 0)/total : 0
  const rate = checks ? correct/checks : 0
  const note = rate>=0.9 ? 'Sehr gut' : rate>=0.75 ? 'Gut' : rate>=0.5 ? 'Befriedigend' : 'Schwach'
  const tempo = seconds.toLocaleString('de-DE', {maximumFractionDigits:1})
  const parts = detailed ? ' (Antwort '+hits+'/'+total+', Frist '+deadlines+'/'+total+', Ordner '+folders+'/'+total+')' : ''
  return note+' · '+correct+' von '+checks+' Treffer'+parts+' · '+valid+' gültig · '+tempo+' s je Mail'
}
