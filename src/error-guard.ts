/** Fängt unerwartete Fehler ab, damit das Board nicht still stehen bleibt. Idee aus OpenWren (ErrorBoundary). */

/** Dieselbe Meldung erscheint höchstens einmal in diesem Abstand. */
const REPEAT_MS=10_000

export function errorText(reason:unknown):string {
  if(reason instanceof Error)return reason.message
  if(typeof reason==='string')return reason
  return 'Unbekannter Fehler'
}

/** Liefert eine Meldefunktion, die gleiche Meldungen innerhalb von 10 s zusammenfasst. */
export function createReporter(show:(text:string)=>void,now:()=>number=Date.now):(reason:unknown)=>void {
  const last=new Map<string,number>()
  return reason=>{
    const text='Unerwarteter Fehler: '+errorText(reason)+'. Das Board läuft weiter.'
    const at=now(),before=last.get(text)
    if(before!==undefined&&at-before<=REPEAT_MS)return
    last.set(text,at)
    show(text)
  }
}

/** Meldet Fehler aus Ereignissen und nicht abgefangenen Promises als Hinweis und in der Konsole. */
export function installErrorGuard(show:(text:string)=>void) {
  const report=createReporter(show)
  window.addEventListener('error',event=>{
    const reason=event.error??event.message
    console.error(reason)
    report(reason)
  })
  window.addEventListener('unhandledrejection',event=>{
    console.error(event.reason)
    report(event.reason)
  })
}
