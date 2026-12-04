/**
 * Gemeinsame Liste aller Tastenkürzel. Hilfe („?“), Kontextmenü und Aktionsleiste lesen daraus.
 * Die Bezeichnungen folgen den Implementierungen in views.ts (Karte, Board), shell.ts, triage.ts,
 * cleanup.ts, correspondence.ts, cockpit.ts und tabs.ts.
 *
 * `id` ist die stabile Aktionskennung für `shortcutFor`, z. B. `shortcutFor('reply')` → 'R'.
 * Kennungen: status-open, status-progress, status-waiting, status-done, move-folder, open (in Outlook),
 * accept-suggestion, details, preview, reply, reply-all, follow-up, snooze, note, focus, navigate,
 * search, escape, undo, zoom-in, zoom-out, zoom-reset, tabs, unanswered, triage, cleanup,
 * cleanup-status, cleanup-back, cleanup-skip, hide-sent, palette, help, shortcuts.
 */
export type ShortcutGroup = 'Karte'|'Board'|'Ansichten'|'Triage'|'Dialoge'
export type ShortcutAction =
  'status-open'|'status-progress'|'status-waiting'|'status-done'|'move-folder'|'open'|'accept-suggestion'|
  'details'|'preview'|'reply'|'reply-all'|'follow-up'|'snooze'|'note'|'focus'|'navigate'|'context-menu'|
  'search'|'escape'|'undo'|'zoom-in'|'zoom-out'|'zoom-reset'|'tabs'|'unanswered'|
  'triage'|'cleanup'|'cleanup-status'|'cleanup-back'|'cleanup-skip'|'hide-sent'|'palette'|'help'|'shortcuts'
export type Shortcut = {id:ShortcutAction, keys:string, action:string, group:ShortcutGroup}

export const shortcutGroups:readonly ShortcutGroup[] = ['Karte','Board','Ansichten','Triage','Dialoge']

const s=(group:ShortcutGroup,id:ShortcutAction,keys:string,action:string):Shortcut=>({id,keys,action,group})

export const shortcuts:readonly Shortcut[] = [
  s('Karte','status-open','1','Status „Offen“ setzen'),
  s('Karte','status-progress','2','Status „In Bearbeitung“ setzen'),
  s('Karte','status-waiting','3','Status „Warten“ setzen'),
  s('Karte','status-done','4','Status „Erledigt“ setzen'),
  s('Karte','move-folder','Strg+1…9','In den n-ten Zielordner verschieben'),
  s('Karte','open','Eingabe','Original in Outlook öffnen'),
  s('Karte','accept-suggestion','Strg+Eingabe','Ablagevorschlag übernehmen'),
  s('Karte','details','Leertaste','Maildetails öffnen'),
  s('Karte','context-menu','Umschalt+F10','Kontextmenü öffnen'),
  s('Karte','preview','Umschalt+Leertaste','Vorschau ein- oder ausblenden'),
  s('Karte','reply','R','Antwort in Outlook vorbereiten'),
  s('Karte','reply-all','Umschalt+R','Allen antworten'),
  s('Karte','follow-up','N','Nachfassdatum setzen (nur bei „Warten“)'),
  s('Karte','snooze','W','Wiedervorlage setzen'),
  s('Karte','note','K','Notiz bearbeiten'),
  s('Karte','focus','F','Karten in den Fokus nehmen oder herausnehmen'),
  s('Karte','navigate','Pfeiltasten','Zwischen Karten und Spalten wechseln (mit Umschalt: Auswahl erweitern)'),
  s('Board','search','Strg+F','Suche aufrufen (von:, an:, betreff:, ordner:, kategorie:, status:, seit:, bis:, hat:anhang, anhang:nein, älter:N, neuer:N, "Phrase", -wort)'),
  s('Board','escape','Escape','Vorschau schließen, dann Auswahl aufheben, dann Filter zurücksetzen'),
  s('Board','undo','Strg+Z','Letzte Aktion rückgängig machen'),
  s('Board','zoom-in','Strg+Plus','Board vergrößern'),
  s('Board','zoom-out','Strg+Minus','Board verkleinern'),
  s('Board','zoom-reset','Strg+0','Boardgröße zurücksetzen'),
  s('Ansichten','tabs','Pfeiltasten','In der Tab-Leiste zum vorherigen oder nächsten Tab'),
  s('Ansichten','tabs','Pos1','In der Tab-Leiste zum ersten Tab'),
  s('Ansichten','tabs','Ende','In der Tab-Leiste zum letzten Tab'),
  s('Ansichten','unanswered','Strg+G','„Gesendet ohne Antwort“ öffnen'),
  s('Triage','triage','Strg+T','Morgen-Triage starten'),
  s('Triage','cleanup','Strg+R','Posteingang aufräumen'),
  s('Triage','cleanup-status','1–4','Beim Aufräumen: Status setzen'),
  s('Triage','cleanup-back','Rücktaste','Beim Aufräumen: zurück zur vorigen Mail'),
  s('Triage','cleanup-skip','Leertaste','Beim Aufräumen: Mail überspringen'),
  s('Dialoge','palette','Strg+K','Befehlspalette öffnen'),
  s('Dialoge','help','F1','Hilfe öffnen'),
  s('Dialoge','shortcuts','?','Tastenkürzel anzeigen'),
  s('Dialoge','hide-sent','Entf','In „Gesendet ohne Antwort“: Eintrag ausblenden'),
  s('Dialoge','escape','Escape','Dialog schließen'),
]

const editable=['snooze','follow-up','focus','preview'] as const
type EditableAction=typeof editable[number]
export function isEditable(action:ShortcutAction):action is EditableAction {
  return editable.some(id=>id===action)
}
const storageKey='board.shortcuts'
const allowed=/^(Strg\+)?(Alt\+)?(Umschalt\+)?([A-ZÄÖÜ0-9]|F(?:[1-9]|1[0-2])|Leertaste)$/
const keyNames:Record<string,string>={' ':'Leertaste',Enter:'Eingabe',Delete:'Entf',Backspace:'Rücktaste',
  Home:'Pos1',End:'Ende','+':'Plus','=':'Plus','-':'Minus',
  ArrowUp:'Pfeil hoch',ArrowDown:'Pfeil runter',ArrowLeft:'Pfeil links',ArrowRight:'Pfeil rechts'}

export function eventKeys(event:KeyboardEvent):string {
  const key=keyNames[event.key]??(event.key.length===1?event.key.toLocaleUpperCase('de'):event.key)
  return [event.ctrlKey||event.metaKey?'Strg':'',event.altKey?'Alt':'',event.shiftKey?'Umschalt':'',key].filter(Boolean).join('+')
}

function fixedShortcut(keys:string) {
  const base=keys.split('+').at(-1)!,ctrl=keys.startsWith('Strg+')
  if(base.startsWith('Pfeil '))return 'navigate'
  if(ctrl&&/^[1-9]$/.test(base))return 'move-folder'
  if(base==='ContextMenu'||keys.endsWith('Umschalt+F10'))return 'context-menu'
  if(base==='Tab')return 'Tab-Navigation'
  // Diese globalen Aktionen reagieren auch bei zusätzlich gedrückten Modifikatortasten.
  const global=ctrl&&['K','T','G','R','F','Z','Plus','Minus','0'].includes(base)?'Strg+'+base:undefined
  const entry=shortcuts.find(s=>!isEditable(s.id)&&(s.keys===keys||s.keys===global||s.keys===base&&['F1','?','Escape'].includes(base)))
  return entry?.id
}

export class ShortcutBindings {
  private custom:Partial<Record<EditableAction,string>>={}
  constructor(private storage?:Pick<Storage,'getItem'|'setItem'>){
    try{
      const saved=JSON.parse(storage?.getItem(storageKey)||'{}')
      for(const id of editable){
        const key=saved?.[id]
        if(typeof key==='string'&&allowed.test(key)&&!fixedShortcut(key))this.custom[id]=key
      }
      if(new Set(editable.map(id=>this.keys(id))).size!==editable.length)this.custom={}
    }catch{/* Gesperrter oder beschädigter Speicher: Standardbelegung verwenden. */}
  }
  keys(action:ShortcutAction):string {
    return (isEditable(action)&&this.custom[action])||shortcuts.find(entry=>entry.id===action)!.keys
  }
  editableAction(keys:string){return editable.find(id=>this.keys(id)===keys)}
  assign(action:EditableAction,keys=shortcuts.find(entry=>entry.id===action)!.keys):string|undefined {
    const owner=fixedShortcut(keys)??this.editableAction(keys)
    if(owner&&owner!==action){
      const label=shortcuts.find(entry=>entry.id===owner)?.action??owner
      return keys+' ist bereits belegt: '+label
    }
    if(!allowed.test(keys))return 'Wähle einen Buchstaben, eine Ziffer, F1–F12 oder die Leertaste, optional mit Strg, Alt oder Umschalt.'
    if(keys===shortcuts.find(entry=>entry.id===action)!.keys)delete this.custom[action]
    else this.custom[action]=keys
    try{this.storage?.setItem(storageKey,JSON.stringify(this.custom))}catch{/* Belegung gilt für diese Sitzung. */}
  }
}
function browserStorage(){try{return window.localStorage}catch{return undefined}}
export const shortcutBindings=new ShortcutBindings(browserStorage())
export function shortcutFor(action:ShortcutAction){return shortcutBindings.keys(action)}
