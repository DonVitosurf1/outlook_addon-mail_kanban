import type {Folder} from './live'

/** Bei älteren Outlook-Brücken dient die Kennung des Posteingangs als Postfachkennung. */
export function folderPinScope(source:string,folders:Folder[]){
  if(source!=='outlook')return source
  const inbox=folders.find(folder=>folder.isInbox)
  const root=inbox?.rootId||folders.find(folder=>folder.rootId)?.rootId
  return 'outlook:'+(root||inbox?.id||folders[0]?.id||'')
}

const unsaved=new Map<string,Set<string>>()
const storagePrefix='mailboard-folder-pins-v1:'

export function readFolderPins(scope:string):Set<string>{
  const pending=unsaved.get(scope)
  if(pending)return pending
  try {
    const saved:unknown=JSON.parse(localStorage.getItem(storagePrefix+scope)??'null')
    if(Array.isArray(saved))return new Set(saved.filter((id):id is string=>typeof id==='string'))
  } catch { /* Beschädigte oder gesperrte Daten lassen die Liste leer starten. */ }
  return new Set()
}

export function setFolderPinned(scope:string,id:string,pinned:boolean){
  const ids=readFolderPins(scope)
  if(pinned)ids.add(id)
  else ids.delete(id)
  try {
    localStorage.setItem(storagePrefix+scope,JSON.stringify([...ids]))
    unsaved.delete(scope)
    return true
  } catch {
    unsaved.set(scope,ids)
    return false
  }
}
