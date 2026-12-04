/** Was eine Version laut CHANGELOG.md geändert hat. Idee aus OpenWren (`src/lib/whatsNew.ts`). */
export type Release={version:string;changes:string[]}

/** Zuletzt gesehene Version; gesetzt nach dem Hinweis oder beim allerersten Start. */
export const SEEN_KEY='outlook-kanban-seen-version'

/** Liest die Abschnitte `## 1.2.3` und ihre `- `-Zeilen in der geschriebenen Reihenfolge. */
export function releases(text:string):Release[] {
  const found:Release[]=[]
  for(const line of text.split(/\r?\n/)){
    const heading=/^## (\d+\.\d+\.\d+)\s*$/.exec(line)
    if(heading)found.push({version:heading[1],changes:[]})
    else if(line.startsWith('- ')&&found.length)found[found.length-1].changes.push(line.slice(2).trim())
  }
  return found
}

/** Vergleicht `1.2.3`-Versionen: negativ, wenn `a` älter ist. */
function compare(a:string,b:string){
  const x=a.split('.').map(Number),y=b.split('.').map(Number)
  return x[0]-y[0]||x[1]-y[1]||x[2]-y[2]
}

/**
 * Änderungen zwischen der zuletzt gesehenen und der laufenden Version, neueste zuerst.
 * Eine Erstinstallation bekommt nichts; ohne gesehene Version nur die laufende.
 */
export function whatsNew(current:string,seen:string|null,firstStart:boolean,log:Release[]):{version:string;changes:string[]}|null {
  if(seen===current||(seen===null&&firstStart))return null
  const changes=log
    .filter(r=>compare(r.version,current)<=0&&(seen===null?r.version===current:compare(r.version,seen)>0))
    .flatMap(r=>r.changes)
  return changes.length?{version:current,changes}:null
}
