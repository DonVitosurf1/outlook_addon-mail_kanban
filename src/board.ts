import {undoLimit} from './undo-limit'
import {describeChange, undoTooltip} from './change-label'
import {showToast, hideToast} from './toast'
import './shell'
import {renderCardContent, type CaseState} from './card-content'
import {colorSettings,applyLaneColor} from './category-colors'
import { useSampleSettings, ask, readLimits, textSnippets, getLegacyConfig, updateConfig } from './data-settings'
import { bindProjectBoard, projectUndoLatest, undoProjectIfLatest, getBoardScope, getLearningScope, getArchiveScope } from './projects'
import demo from './demo.json'
import { countsAsFiling, LiveBoard, omittedFolderNote, type Folder, type Invoke } from './live'
import { BUSY_UNDO, UNDO_FAILED, offerUndoSkip } from './undo-ui'
import { initSemanticSearch, renderSimilar } from './semantic-search'
import { readerActions } from './mail-actions'
import { runMailAction, localAiEnabled, type FeedbackRevert, setAiLive, suggestFolder, recordFiling, renderAiSettings, renderAnalysis, restoreAnalysis, rejectSuggestion, bindAiBoard, queueAnalyses, trustedFolderBatch } from './ai'
import { BoardViews, matchesQuery } from './views'
import { initCorrespondence, demoSentRows } from './correspondence'
import { initCockpit, recordWeekly } from './cockpit'
import { maybeIntro } from './intro'
import { outlookLoadError } from './outlook-link'
import { initTriage } from './triage'
import { followSourceText, suggestFollowUp, type FollowSuggestion } from './follow-up'
import { localDay } from './views-logic'
import { initRoutines, markRoutine } from './routines'
import { initCalendar } from './calendar'
import { renderMailTasks } from './mail-tasks'
import { renderCaseSteps } from './case-steps'
import { caseLimits, initCaseSuggest } from './case-suggest'
import { allCases, initCases, toggleCaseItem } from './cases'
import { eventKeys, shortcutFor, type ShortcutAction } from './shortcuts'
import { caseMails, caseNames, caseProgress, caseTag, CASE_PREFIX, focusTarget, FOCUS_TAG, hasFocus, withTag, type RoutineAction } from './planning-logic'
import { lastTriage, loadCases, loadRoutines, loadQuickSteps, loadSavedViews, saveSavedViews, skipFocus, updateCase, useSamplePlanning } from './planning-store'
import { boardFilterUsesOperators, matchesSearch } from './search-query'
import { rememberView } from './saved-views'
import { archiveSkipReason, applyPatch, compileQuickStep } from './quick-steps'
import { mountQuickStepEditor } from './quick-step-editor'
import { CapacitiesSyncError, capacitiesMailRecord, capacitiesNoteMarkdown, capacitiesPageMarkdown, capacitiesPersonAddress, capacitiesPersonName, capacitiesStamp, capacitiesSupplement, capacitiesToken, capacitiesWebLinks, saveAtomicNote, saveCapacitiesMail, saveCapacitiesToken, saveMailAsNote, saveMailLinks, syncCaseToCapacities } from './capacities'
import { useSampleFeedback } from './ai-feedback'
import { currentView, initTabs } from './tabs'
import { initNavToggle } from './nav-toggle'
import { folderPinScope, readFolderPins, setFolderPinned } from './folder-pins'
import { initTheme } from './theme'
import { initSetup, type OffBoardMail, type SetupFolder } from './setup'
import './setup-outliers'
import './setup-refine'
import './setup-profiles'
import './setup-compare'
import './setup-inbox'
import {element as tag} from './dom'
import { initWhatsNew } from './whats-new-ui'
import { initSearchChips } from './search-chips'
import { installErrorGuard } from './error-guard'

type Counter='filed'|'followed_up'|'snoozed'
type Field = 'note'|'followUp'|'snoozeUntil'
type Mail = typeof demo[number] & {folderId?:string; folderPath?:string; hasStatus?:boolean; statusSince?:string; received?:string; note?:string; followUp?:string; snoozeUntil?:string; aiSummary?:string; needsReply?:boolean; deadline?:string}
declare global { interface Window { __TAURI__?: {core:{invoke:Invoke}} } }
const states = ['Offen','In Bearbeitung','Warten','Erledigt']
/** Alter der Beispielmails in Stunden: einige frisch, einige Tage alt. */
const demoAgesHours=[3,26,7,52,30,76,5,100,2,124,28,148,9,172]
/** Zeigt die Stärken des Boards: Antwort nötig, Frist, Nachfassen, Notiz und ein Vorgang. Termine liegen in der Zukunft, damit nichts als fällig gilt. */
function demoExtras(id:string):Partial<Mail>{
  const inDays=(days:number)=>{const d=new Date();d.setDate(d.getDate()+days);return localDay(d)}
  switch(id){
    case 'DEMO0001':return {needsReply:true}
    case 'DEMO0003':return {note:'Zugang zum Labor am Samstag klären'}
    case 'DEMO0004':return {deadline:inDays(3),tags:['Wichtig','Vorgang: Beschaffung Filterspitzen']}
    case 'DEMO0000':case 'DEMO0008':return {tags:['Wichtig','Vorgang: Beschaffung Filterspitzen']}
    case 'DEMO0009':return {followUp:inDays(2)}
    default:return {}
  }
}
const demoFolders:Folder[] = [...new Set(['Posteingang','Organisation','Pipettenspitzen',...demo.map(m=>m.folder)])].map(name=>({id:name,name,path:name}))
const el = <T extends HTMLElement>(id:string) => document.getElementById(id) as T
const search = el<HTMLInputElement>('search')
let semantic:ReturnType<typeof initSemanticSearch<Mail>>|undefined
const syncSearchChips=initSearchChips(search,el('searchChips'),()=>boardFilterUsesOperators(!!semantic?.active()))
installErrorGuard(text=>showToast(text))
initWhatsNew()
const dialog = el<HTMLDialogElement>('detail')
const undoButton = el<HTMLButtonElement>('undo')
const inboxButton=el<HTMLButtonElement>('loadInbox')
const back=el<HTMLButtonElement>('backDemo')
const core=window.__TAURI__?.core
const pythonBoard=document.documentElement.dataset.pythonBoard
const service=core && new LiveBoard((command,args)=>core.invoke(command,args),(delta,occurredAt)=>recordWeekly(true,'filed',delta,occurredAt),pythonBoard==='live'?mayMove:undefined)
function mayMove(){return getLegacyConfig().allow_move===true}
const storageKey='outlook-kanban-demo-positions-v1'
let demoSteps=0
const demoUndo:{mails:Mail[],events:Counter[],label?:string}[]=[]
let demoMails:Mail[]=[]
let mails:Mail[]=[]
let folders:Folder[]=[]
type Mailbox='outlook'|'demo'|'offline'
const transportLabels={
  helper:'Klassisches Outlook · C#-Helfer',
  python:'Klassisches Outlook · Python-Server',
  'server-demo':'Beispielpostfach · Python-Server',
}
type Transport=keyof typeof transportLabels
type BoardRead={source?:Transport;rows:Mail[]}
type FolderPage={cards:Mail[];next:string|null}
let activeTransport:Transport|undefined
let mailbox:Mailbox='offline'
const isLive=()=>mailbox==='outlook'
const hasMailbox=()=>mailbox!=='offline'
let busy=false
let connection:object|undefined
let launchingTest=false
let scope=''
function newFolderHistory(){
  return {cursor:undefined as string|null|undefined,loading:false,renderOnReturn:false,snapshot:new Map<string,Mail>()}
}
let folderHistory=newFolderHistory()
let selected:Mail|undefined
let syncColors:ReturnType<typeof colorSettings>
let correspondence:ReturnType<typeof initCorrespondence>
let cockpit:ReturnType<typeof initCockpit>
let views:BoardViews
let triage:ReturnType<typeof initTriage>|undefined
let cases:ReturnType<typeof initCases>|undefined
let caseSuggest:ReturnType<typeof initCaseSuggest>|undefined
let calendarView:ReturnType<typeof initCalendar>|undefined
let setup:ReturnType<typeof initSetup>|undefined
let suggestionVersion=0
let currentSuggestion:((apply:boolean)=>Promise<void>)|undefined
let reloadPending=false

function notify(text:string) {
  el('message').textContent=text
  if(dialog.open) el('openError').textContent=text
}
function errorText(e:unknown) {return e instanceof Error?e.message:String(e)}

async function exclusive(action:()=>Promise<void>) {
  if(busy) return
  busy=true
  try { controls(); await action() }
  catch(e) {notify(errorText(e))}
  finally {
    busy=false;controls()
    if(reloadPending) queueMicrotask(reloadFolders)
  }
}
function controls() {
  const loadOlder=el<HTMLButtonElement>('loadOlder')
  el('folderHistory').hidden=!isLive()||!scope||scope==='__backlog'
  loadOlder.disabled=busy||!!connection||folderHistory.loading
  loadOlder.hidden=folderHistory.cursor===null
  el('folderHistoryStatus').textContent=folderHistory.loading?'Lädt …':folderHistory.cursor===null?'Alle verfügbaren Mails geladen.':''
  inboxButton.disabled=el<HTMLButtonElement>('connectOutlook').disabled=busy||!!connection
  el<HTMLButtonElement>('outlookTest').disabled=launchingTest
  back.disabled=busy
  undoButton.disabled=busy||!(isLive()?(service?.canUndo||projectUndoLatest()):demoUndo.length)
  undoButton.title=undoTooltip(latestUndoLabel())
  for(const id of ['folder','status','suggestFolder','applySuggestion','openOriginal'])
    el<HTMLButtonElement>(id).disabled=busy
}
/** Beschriftung des Schritts, den Rückgängig gerade zurücknimmt. Bei Projektänderungen unbekannt. */
function latestUndoLabel() {
  if(!hasMailbox())return undefined
  if(!isLive())return demoUndo.at(-1)?.label
  if(projectUndoLatest()>=(service?.latest||0))return undefined
  return service?.latestLabel
}
function saveDemo() {
  try {
    const entries=demoMails.map(m=>[m.id,{status:m.status,folder:m.folder,note:m.note,followUp:m.followUp,snoozeUntil:m.snoozeUntil,tags:m.tags}])
    localStorage.setItem(storageKey,JSON.stringify(Object.fromEntries(entries)))
  } catch {notify('Deine Änderungen gelten nur für diese Sitzung.')}
}
function loadDemo() {
  try {
    const saved=JSON.parse(localStorage.getItem(storageKey)||'{}')
    for(const row of demoSentRows()){
      if(saved?.[row.id])demoMails.push({...row,body:'',folder:'Gesendet',tags:[],attachments:[],status:'Warten'})
    }
    for(const m of demoMails) {
      const p=saved?.[m.id]
      if(!p||!states.includes(p.status)||!demoFolders.some(f=>f.name===p.folder)) continue
      m.status=p.status; m.folder=p.folder
      for(const field of ['note','followUp','snoozeUntil'] as const)
        if(typeof p[field]==='string') m[field]=p[field]
      if(Array.isArray(p.tags)&&p.tags.every((x:unknown)=>typeof x==='string')) m.tags=p.tags
    }
  } catch {notify('Das Demo-Postfach startet mit den Beispieldaten.')}
}
function changeDemo(action:()=>void,events:Counter[]=[],label?:string) {
  if(mailbox!=='demo')return
  const before=structuredClone(demoMails)
  action()
  demoSteps++
  demoUndo.push({mails:before,events,label})
  if(demoUndo.length>undoLimit)demoUndo.shift()
  for(const event of events)cockpit.record(event)
  saveDemo()
  render()
}
function fillOptions(select:HTMLSelectElement,options:{id:string;label:string}[]) {
  select.replaceChildren(...options.map(o=>new Option(o.label,o.id)))
}
function hydrate(rows:Mail[],items:Folder[]){
  const paths=new Map(items.map(f=>[f.id,f.path||f.name]))
  for(const mail of rows){mail.folderPath=paths.get(mail.folderId||'')||mail.folder;restoreAnalysis(mail)}
}
function showSource(source:Mailbox,transport?:Transport) {
  activeTransport=transport
  document.querySelector<HTMLElement>('.foot')!.textContent=transport?transportLabels[transport]:
    source==='outlook'?'Klassisches Outlook':source==='demo'?'Beispielpostfach':'Kein Postfach verbunden'
}
function sourceUpdated(rows:Mail[],source:Mailbox,items:Folder[],key:string,transport?:Transport) {
  const outlook=source==='outlook'
  const sample=source==='demo'||transport==='server-demo'
  const switched=source!==mailbox || (transport==='server-demo')!==(activeTransport==='server-demo')
  if(source!==mailbox)search.value=''
  // Eine Rückmeldung mit Rückgängig gehört zum bisherigen Postfach.
  if(source!==mailbox)hideToast()
  if(dialog.open)dialog.close()
  suggestionVersion++
  folderHistory=newFolderHistory()
  mailbox=source;mails=rows;folders=items;scope=key;selected=undefined
  useSampleSettings(sample)
  useSamplePlanning(sample)
  if(switched)refreshQuickEditor()
  useSampleFeedback(sample)
  setAiLive(outlook&&!sample,sample?'demo':source)
  bindProjectBoard(outlook?service:undefined)
  if(outlook)hydrate(rows,items)
  views.resetSelection()
  back.hidden=source==='demo'
  inboxButton.textContent=outlook?'Aktualisieren':(source==='demo'?'Zu Outlook wechseln':'Erneut verbinden')
  el('connectOutlook').hidden=source!=='offline'||!service
  el('openSettings').hidden=el('dataSettings').hidden=source==='demo'
  showSource(source,transport)
  fillOptions(el('folder'),folders.map(f=>({id:f.id,label:f.path||f.name})))
  render()
  if(outlook)void queueAnalyses()
  void syncColors?.(outlook)
  void correspondence?.refresh()
  maybeIntro(source)
}
function boardFolders(list:Folder[], paths:string[]) {
  const targets=new Set(paths.map(p=>p.toLocaleLowerCase('de')))
  return list.filter(f=>targets.has(f.path.toLocaleLowerCase('de')))
}
function learnerFolders() {
  if(!isLive())return mailbox==='demo'?demoFolders:[]
  return boardFolders(folders,getLearningScope()??getBoardScope())
}
async function readRows(key:string,list:Folder[]):Promise<BoardRead> {
  const command=key==='__backlog'?'outlook_backlog':key?'outlook_folder':'outlook_board'
  const args=key==='__backlog'?{}:key?{folder:key,...readLimits()}:
    {folders:boardFolders(list,getBoardScope()).map(f=>f.id),...readLimits()}
  const result=await service!.json<BoardRead|Mail[]>(command,{...args,withSource:true})
  if(Array.isArray(result))return {rows:result} // Ältere Brücken liefern nur die Karten.
  if(!result?.source||!Object.hasOwn(transportLabels,result.source)||!Array.isArray(result.rows))
    throw new Error('Das Board konnte die Mailliste und ihre Quelle nicht bestimmen.')
  return result
}
async function refresh(key=scope) {
  if(!service)return
  const {rows,source}=await readRows(key,folders)
  sourceUpdated(rows,'outlook',folders,key,source)
}
async function loadFolderHistory() {
  const state=folderHistory,folder=scope
  if(!service||!isLive()||!folder||folder==='__backlog'||busy||state.loading||state.cursor===null)return
  state.loading=true
  controls()
  const current=()=>folderHistory===state&&!busy
  try{
    const seen=new Set(mails.map(mail=>mail.id))
    const extra:Mail[]=[]
    const visited=new Set<string>()
    let cursor:string|null|undefined=state.cursor
    do{
      const limit=50-extra.length
      const page:FolderPage=await service.json('outlook_folder_page',{folder,limit,cursor})
      if(!current())return
      if(!page||!Array.isArray(page.cards)||page.cards.length>limit||
        !(page.next===null||typeof page.next==='string'&&page.next.length>0)||
        page.cards.some(mail=>!mail?.id||mail.folderId!==folder))
        throw new Error('Outlook lieferte eine ungültige Ordnerseite.')
      for(const row of page.cards){
        if(!seen.has(row.id)){seen.add(row.id);extra.push(row)}
      }
      if(page.next!==null){
        if(visited.has(page.next)||page.next===state.cursor)throw new Error('Outlook konnte die nächste Seite nicht bestimmen.')
        visited.add(page.next)
      }
      cursor=page.next
    }while(cursor!==null&&extra.length<50)
    hydrate(extra,folders)
    for(const row of mails)state.snapshot.set(row.id,row)
    for(const row of extra)state.snapshot.set(row.id,row)
    state.cursor=cursor
    mails=[...mails,...extra]
    if(currentView()==='board')render(true)
    else state.renderOnReturn=true
    notify(extra.length+' weitere Mails geladen.')
  }catch(error){
    if(current())notify('Ältere Mails konnten nicht geladen werden. '+errorText(error))
  }finally{
    state.loading=false
    if(folderHistory===state)controls()
  }
}
// Unabhängig von busy/connection: Das Testfenster hilft gerade dann, wenn eine Verbindung hängt.
async function openOutlookTest() {
  if(!service||launchingTest)return
  launchingTest=true
  controls()
  notify('Outlook-Testfenster wird gestartet …')
  try {
    await service.invoke('outlook_test_window')
    notify('Outlook-Testfenster gestartet. Es liest den Posteingang. Das Board bleibt unverändert.')
  } catch(error) {
    notify(errorText(error))
  } finally {
    launchingTest=false
    controls()
  }
}
async function connect(startOutlook=false) {
  if(!service||busy||connection)return
  const request={}
  const wasLive=isLive()
  const previousScope=wasLive?scope:''
  const load=async()=>{
    connection=request
    if(!wasLive)sourceUpdated([],'offline',[],'')
    controls()
    notify(startOutlook?'Outlook wird gestartet …':'Outlook-Postfach wird geladen …')
    try{
      if(startOutlook)await service.invoke('outlook_connect')
      if(connection!==request)return
      const list=await service.json<Folder[]>('outlook_folders')
      if(connection!==request)return
      const key=list.some(f=>f.id===previousScope)?previousScope:''
      const {rows,source}=await readRows(key,list)
      if(connection!==request)return
      sourceUpdated(rows,'outlook',list,key,source)
      const note=omittedFolderNote(list)
      notify(mails.length+' Mails geladen.'+(note?' '+note:''))
    }catch(error){
      if(connection!==request)return
      sourceUpdated([],'offline',[],'')
      notify(outlookLoadError(errorText(error)))
    }finally{
      if(connection===request)connection=undefined
      controls()
    }
  }
  if(wasLive)await exclusive(load)
  else await load()
}
function confirmMove(question:string,confirmLabel='Verschieben') {
  const prompt=el<HTMLDialogElement>('moveConfirm')
  el('moveQuestion').textContent=question
  el('moveConfirmOk').textContent=confirmLabel
  prompt.returnValue='cancel'
  return new Promise<boolean>(resolve=>{
    prompt.addEventListener('close',()=>{el('moveConfirmOk').textContent='Verschieben';resolve(prompt.returnValue==='confirm')},{once:true})
    prompt.showModal()
  })
}

function archiveFolder(needAllowed=true){
  const path=getArchiveScope()
  return isLive() && (!needAllowed || mayMove()) && path?folders.find(f=>f.path===path):undefined
}
function isInInbox(mail:Mail) {return folders.some(f=>f.isInbox && f.id===mail.folderId)}
function archiveCandidates(){
  const days=Number(getLegacyConfig().archive_after_days??7)
  if(!archiveFolder()||days<=0)return []
  const cutoff=Date.now()-days*86400000
  return mails.filter(m=>isInInbox(m)&&m.status==='Erledigt'&& Date.parse(m.statusSince||m.received||'')<=cutoff)
}
let mutationVersion=0
function needsStatus(mail:Mail,value:string){
  return mail.status!==value || mail.hasStatus===false
}
/**
 * `tagsFor` berechnet die Kategorien je Mail, etwa beim Umschalten des Fokus für eine gemischte Auswahl.
 * `offBoard` (nur Outlook): Mails, die nicht auf dem Board stehen, etwa Lernbeispiele aus der Ausreißerprüfung (E3).
 * Sie laufen mit derselben Bestätigung, demselben Undo-Schritt und derselben Rückmeldung. `moved` meldet jede verschobene Mail (bisherige ID),
 * `failed` zusätzlich zur Meldungszeile den Fehlertext.
 */
type Mutation={kind:'move'|'status'|'tags'|Field;value:string|string[];status?:string;tagsFor?:(mail:Mail)=>string[];offBoard?:Mail[];moved?:(id:string)=>void;failed?:(text:string)=>void}
const assignCase=(ids:string[],name:string,on:boolean)=>applyChange(ids,{kind:'tags',value:[],tagsFor:m=>withTag(m.tags,caseTag(name),on)})
/**
 * Ergebnis einer Änderung: `recorded` mit neuem Rückgängig-Schritt, `unchanged` ohne Fehler, aber ohne Schritt
 * (Outlook hatte den Wert schon oder es gab nichts zu tun), `failed` bei Fehler, Abbruch oder beschäftigtem Board.
 */
export type ChangeOutcome='recorded'|'unchanged'|'failed'
async function change(ids:string[],action:Mutation){await applyChange(ids,action)}
function configuredFollowDays(){
  const raw=getLegacyConfig().follow_up_days
  return typeof raw==='number'&&Number.isInteger(raw)&&raw>=1&&raw<=365?raw:5
}
function askFollowUp(rows:{mail:Mail;suggestion:FollowSuggestion}[]){
  return new Promise<{mail:Mail;day:string}[]|undefined>(resolve=>{
    const dialog=document.createElement('dialog');dialog.setAttribute('aria-label','Nachfassen vorschlagen')
    const title=tag('h2','Nachfassen vorschlagen');dialog.append(title)
    const shared=rows.every(row=>row.suggestion.day===rows[0].suggestion.day)
    let input:HTMLInputElement|undefined
    if(shared){
      const row=rows[0]
      const who=rows.length===1?'Für „'+(row.mail.subject||'(ohne Betreff)')+'“':rows.length+' Mails'
      const days=row.suggestion.source==='frist'?'':', '+row.suggestion.days+(row.suggestion.days===1?' Tag':' Tage')
      const text=tag('p',who+': '+followSourceText[row.suggestion.source]+days+'.')
      const label=tag('label','Nachfassen am ')
      input=document.createElement('input');input.type='date';input.value=row.suggestion.day;input.required=true
      label.append(input);dialog.append(text,label)
      if(rows.length>1)dialog.append(tag('p',rows.map(r=>r.mail.subject||'(ohne Betreff)').join(' · ')))
    }else{
      const list=document.createElement('ul')
      for(const row of rows){
        const item=tag('li',(row.mail.subject||'(ohne Betreff)')+' · '+row.suggestion.day+' · '+followSourceText[row.suggestion.source])
        list.append(item)
      }
      dialog.append(list)
    }
    const actions=tag('div','');actions.className='dialog-actions'
    const cancel=tag('button','Nicht jetzt');cancel.type='button';cancel.onclick=()=>dialog.close()
    const ok=tag('button','Nachfassen setzen');ok.type='button';ok.className='primary'
    ok.onclick=()=>{if(input&&!input.value)return;dialog.close('ok')}
    actions.append(cancel,ok);dialog.append(actions)
    dialog.onclose=()=>{
      const day=input?.value,accepted=dialog.returnValue==='ok'
      dialog.remove()
      resolve(accepted?rows.map(row=>({mail:row.mail,day:day||row.suggestion.day})):undefined)
    }
    document.body.append(dialog);dialog.showModal();(input||cancel).focus()
  })
}
async function offerFollowUp(ids:string[]){
  const today=localDay()
  const rows=mails.filter(m=>ids.includes(m.id)&&m.status==='Warten'&&!m.followUp)
    .map(mail=>({mail,suggestion:suggestFollowUp(mail,mails,{today,defaultDays:configuredFollowDays()})}))
  if(!rows.length)return
  const chosen=await askFollowUp(rows)
  if(!chosen)return
  const groups=new Map<string,string[]>()
  for(const row of chosen){
    const list=groups.get(row.day)||[]
    list.push(row.mail.id)
    groups.set(row.day,list)
  }
  for(const [day,group] of groups)await change(group,{kind:'followUp',value:day})
}
async function setStatus(ids:string[],value:string,extra:Partial<Mutation>={}){
  const outcome=await applyChange(ids,{...extra,kind:'status',value})
  if(value==='Warten'&&outcome==='recorded')await offerFollowUp(ids)
}
async function applyChange(ids:string[],action:Mutation):Promise<ChangeOutcome> {
  if(action.offBoard&&!isLive())return 'failed'
  let outcome:ChangeOutcome='failed'
  await exclusive(()=>reporting(action.failed,async()=>{
    const rows=action.offBoard?.filter(m=>ids.includes(m.id))??mails.filter(m=>ids.includes(m.id))
    const field=action.kind
    const value=action.value as string
    const wanted=(m:Mail)=>action.tagsFor?action.tagsFor(m):action.value as string[]
    const todo=rows.filter(m=>{
      if(field==='move')return (m.folderId||m.folder)!==value || (!!action.status && needsStatus(m,action.status))
      if(field==='status')return needsStatus(m,value)
      if(field==='tags')return JSON.stringify(m.tags)!==JSON.stringify(wanted(m))
      return m[field]!==value
    })
    if(!todo.length){outcome='unchanged';return}
    const added:string[]=[],removed:string[]=[]
    if(field==='tags')for(const m of todo){
      const next=wanted(m).map(t=>t.toLowerCase()),prev=m.tags.map(t=>t.toLowerCase())
      added.push(...wanted(m).filter(t=>!prev.includes(t.toLowerCase())))
      removed.push(...m.tags.filter(t=>!next.includes(t.toLowerCase())))
    }
    const dest=folders.find(f=>f.id===value)
    if(field==='move'&&!dest)throw new Error('Zielordner nicht verfügbar.')
    const moving=field==='move'?todo.filter(m=>(m.folderId||m.folder)!==value):[]
    const archive=field==='status' && value==='Erledigt'?archiveFolder(false):undefined
    const archiving=archive?todo.filter(isInInbox):[]
    const summary=describeChange({kind:field,value:action.value,count:todo.length,folder:field==='move'?(dest!.name):undefined,added,removed},FOCUS_TAG,CASE_PREFIX)
    const label=todo.length===1?'„'+todo[0].subject+'“':todo.length+' Mails'
    let question=''
    if(moving.length)question=label+' nach „'+(dest!.path||dest!.name)+'“ verschieben'+(action.status?' und auf „'+action.status+'“ setzen':'')+'?'
    if(archiving.length)question=label+' als erledigt markieren und '+archiving.length+' aus dem Posteingang nach „'+archive!.path+'“ archivieren?'
    const needsAllow=isLive() && !mayMove() && (moving.length>0 || archiving.length>0)
    if(moving.length){
      const sources=[...new Set(moving.map(m=>folders.find(f=>f.id===m.folderId)?.path||m.folder).filter(Boolean))]
      if(sources.length)question+=' Ausgangsordner: '+sources.join(', ')+'.'
    }
    if(isLive()&&question)question+=' Die Änderung erfolgt im verbundenen Postfach.'
    if(needsAllow)question='Das Board darf noch keine Mails in Outlook verschieben. Jetzt erlauben und '+question
    if(isLive() && question && !await confirmMove(question,needsAllow?'Erlauben und verschieben':'Verschieben')) {
      if(selected)fillDetail(selected)
      return
    }
    if(needsAllow){
      updateConfig({allow_move:true})
      const toggle=document.querySelector<HTMLInputElement>('#allowMove')
      if(toggle)toggle.checked=true
      render()
    }
    if(!isLive()) {
      const events:Counter[]=field==='move'?moving.filter(()=>dest?.name!=='Posteingang').map(()=>'filed'):
        field==='followUp'&&value?todo.map(()=>'followed_up'):field==='snoozeUntil'&&value?todo.map(()=>'snoozed'):[]
      changeDemo(()=>{for(const m of todo) {
        if(field==='move'){m.folder=value;if(action.status)m.status=action.status}
        else if(field==='tags')m.tags=[...wanted(m)]
        else m[field]=value
      }},events,summary)
      // Rückmeldung zum Ablagevorschlag (B1), im Beispielpostfach nur im Speicher. Rückgängig nimmt sie zurück.
      if(field==='move'&&dest!.name!=='Posteingang')revertWithStep(moving.map(m=>recordFiling(m,dest!.path||dest!.name)))
      outcome='recorded'
      showToast(summary,undoThisStep())
      if(selected)fillDetail(selected)
      return
    }
    mutationVersion++
    const before=undoMarker(), reverts:(FeedbackRevert|undefined)[]=[]
    await service!.writeBatch(async()=>{
      const batch=service!.begin(summary)
      const errors:string[]=[]
      let succeeded=0
      for(const m of todo) {
        try {
          if(!m.folderId)throw new Error('Quellordner fehlt. Bitte Outlook aktualisieren.')
          if(field==='move') {
            let id=m.id
            if(m.folderId!==value){
              const countAsFiled=countsAsFiling(dest!,getArchiveScope())
              id=await service!.move(batch,m.id,m.folderId,value,countAsFiled)
              folderHistory.snapshot.delete(m.id)
              mails=mails.filter(x=>x!==m)
              if(countAsFiled){
                if(learnerFolders().some(f=>f.id===value)){
                  try {reverts.push(recordFiling(m,dest!.path||dest!.name))} catch { /* Outlook already saved the move. */ }
                }
              }
              action.moved?.(m.id)
            }
            if(action.status && needsStatus(m,action.status)){
              try {await service!.status(batch,id,value,action.status);m.status=action.status;m.hasStatus=true}
              catch(e){throw new Error((id===m.id?'':'Verschoben. ')+'Statusänderung fehlgeschlagen: '+errorText(e))}
            }
          } else if(field==='status') {
            await service!.status(batch,m.id,m.folderId,value)
            m.status=value;m.hasStatus=true
            if(archive && isInInbox(m)){
              try {
                await service!.move(batch,m.id,m.folderId,archive.id,false)
                folderHistory.snapshot.delete(m.id)
                mails=mails.filter(x=>x!==m)
              }
              catch(e){throw new Error('Status geändert. Archivieren fehlgeschlagen: '+errorText(e))}
            }
          } else if(field==='tags') {
            m.tags=await service!.tags(batch,m.id,m.folderId,m.tags,wanted(m))
          } else {
            await service!.field(batch,m.id,m.folderId,field,value)
            m[field]=value
          }
          if(field==='followUp'&&value)cockpit.record('followed_up')
          if(field==='snoozeUntil'&&value)cockpit.record('snoozed')
          succeeded++
        } catch(e) {errors.push(errorText(e))}
      }
      if(dialog.open)dialog.close()
      render()
      try {await refresh()} catch(e) {errors.push('Aktualisieren: '+errorText(e))}
      if(undoMarker()!==before)revertWithStep(reverts)
      if(errors.length){const text=succeeded+' von '+todo.length+' geändert. '+errors.join(' · ');notify(text);action.failed?.(text)}
      else if(undoMarker()!==before){outcome='recorded';notify('');showToast(summary,undoThisStep())}
      // Outlook hatte die Werte schon: kein eigener Schritt, also auch kein Rückgängig, das einen früheren träfe.
      else{outcome='unchanged';notify('');showToast(summary+' (in Outlook war das schon so)')}
    })
  }))
  return outcome
}
/** Gibt einen Fehler zusätzlich an `failed` weiter, bevor `exclusive` ihn in der Meldungszeile zeigt. */
function reporting(failed:((text:string)=>void)|undefined,action:()=>Promise<void>){
  return failed?action().catch(e=>{failed(errorText(e));throw e}):action()
}
/** Kennung des letzten Rücknahme-Schritts, um einen eigenen Schritt später gezielt zurückzunehmen. */
function undoMarker(){return isLive()?(service?.latest||0)+':'+projectUndoLatest():String(demoSteps)}
/**
 * Nimmt den Schritt `marker` zurück, wenn er noch der neueste ist. `done`: zurückgenommen, `stale`: danach wurde etwas anderes geändert,
 * `busy`: das Board ist beschäftigt, nichts geändert, `failed`: die Rücknahme ist gescheitert oder wurde abgebrochen, der Schritt bleibt,
 * `skipped`: der Schritt wurde übersprungen (der aktuelle Outlook-Wert bleibt). Fehler und Überspringen stehen schon in der Meldungszeile.
 */
async function undoIfLatest(marker:string):Promise<UndoOutcome>{
  if(undoMarker()!==marker)return 'stale'
  if(busy)return 'busy'
  if(await undo())return 'done'
  return undoMarker()===marker?'failed':'skipped'
}
type UndoOutcome='done'|'stale'|'busy'|'failed'|'skipped'
/** Rückgängig für die Rückmeldung: nimmt nur den gerade aufgezeichneten Schritt zurück, nie einen späteren. */
function undoThisStep(){
  const marker=undoMarker()
  const run=()=>void undoIfLatest(marker).then(outcome=>{
    // Beschäftigt: die Rückmeldung erscheint erneut mit Rückgängig, solange der Schritt der neueste bleibt.
    if(outcome==='busy')showToast(BUSY_UNDO,run)
    else if(outcome==='failed')showToast(UNDO_FAILED,run)
    else if(outcome==='stale')showToast('Rückgängig nicht mehr möglich, weil danach etwas anderes geändert wurde.')
  })
  return run
}
/** Aufgaben nach der Rücknahme eines bestimmten Schritts (Rückmeldung oder Strg+Z), je Kennung. Nur für diese Sitzung. */
const undoHooks=new Map<string,()=>void>()
/** Merkt `run` für den zuletzt aufgezeichneten Schritt. Direkt nach der Änderung aufrufen. */
function afterUndo(run:()=>void){
  const marker=undoMarker(),previous=undoHooks.get(marker)
  undoHooks.set(marker,previous?()=>{previous();run()}:run)
  // Der Stapel hält höchstens `undoLimit` Schritte. Ältere Kennungen sind nicht mehr erreichbar.
  for(const key of [...undoHooks.keys()].slice(0,Math.max(0,undoHooks.size-4*undoLimit)))undoHooks.delete(key)
}
/** Nimmt Rückmeldungen (B1) mit dem gerade aufgezeichneten Schritt zurück, wenn er rückgängig gemacht wird. */
function revertWithStep(reverts:readonly (FeedbackRevert|undefined)[]){
  const list=reverts.filter((r):r is FeedbackRevert=>!!r)
  if(list.length)afterUndo(()=>{for(const revert of list)revert()})
}
function runUndoHook(marker:string){
  const hook=undoHooks.get(marker)
  undoHooks.delete(marker)
  try{hook?.()}catch(e){notify(errorText(e))}
}
/** Nimmt den letzten Schritt zurück. Liefert, ob das gelang (falsch bei beschäftigtem Board, Fehler, Abbruch oder Überspringen). */
async function undo():Promise<boolean> {
  if(!hasMailbox())return false
  let undone=false
  await exclusive(async()=>{
    const label=latestUndoLabel(),marker=undoMarker()
    const done=()=>{undone=true;showToast(label?'Zurückgenommen: '+label:'Änderung rückgängig gemacht.');runUndoHook(marker)}
    if(isLive()) {
      // Ein Schritt, der nicht ganz zurückgeht, lässt sich überspringen, damit er den Stapel nicht blockiert.
      const offerSkip=async(error:unknown)=>notify(await offerUndoSkip(document.body,error))
      await service!.writeBatch(async()=>{
        try {if(await undoProjectIfLatest(service?.latest||0)){done();return}}
        catch(error){await offerSkip(error);return}
        if(!service?.canUndo)return
        // Das Nachlesen darf einen bereits ausgeführten Schritt nicht als übersprungen melden.
        let reverted=false
        try {await service.undo(step=>{
          if(step.kind==='field'&&step.value&&step.field==='followUp')cockpit.record('followed_up',-1)
          if(step.kind==='field'&&step.value&&step.field==='snoozeUntil')cockpit.record('snoozed',-1)})
          reverted=true
        } catch(error){
          await offerSkip(error)
        }
        try {await refresh()}
        catch(error){notify('Aktualisieren: '+errorText(error))}
        if(reverted)done()
      })
    } else {
      const old=demoUndo.pop()
      if(!old)return
      // Neue Kennung, damit eine ältere Rückmeldung nicht den nächsten Schritt zurücknimmt.
      demoSteps++
      for(const event of old.events)cockpit.record(event,-1)
      demoMails=old.mails;sourceUpdated(demoMails,'demo',demoFolders,scope);saveDemo()
      done()
    }
  })
  return undone
}
function dropZone(node:HTMLElement,action:(ids:string[])=>void) {
  const mime='application/x-mailboard-item'
  node.ondragover=e=>{if(!busy&&e.dataTransfer?.types.includes(mime)){e.preventDefault();node.classList.add('over')}}
  node.ondragleave=()=>node.classList.remove('over')
  node.ondrop=e=>{
    node.classList.remove('over')
    const mail=mails.find(m=>m.id===e.dataTransfer?.getData(mime))
    if(mail){e.preventDefault();action(views.selectedIds(mail.id))}
  }
}
function toggleFocus(ids:string[]) {
  const rows=mails.filter(m=>ids.includes(m.id)),on=focusTarget(rows)
  return change(ids,{kind:'tags',value:[],tagsFor:m=>withTag(m.tags,FOCUS_TAG,on)})
}
const draftOnly='Entwürfe gibt es nur im Outlook-Postfach.'
const detailDate=new Intl.DateTimeFormat('de-DE',{dateStyle:'medium',timeStyle:'short'})
function fillDetailBar(mail:Mail) {
  for(const b of dialog.querySelectorAll<HTMLButtonElement>('button[data-key]')){
    const keys=shortcutFor(b.dataset.key as ShortcutAction)
    b.setAttribute('aria-keyshortcuts',keys.replace('Strg','Control').replace('Umschalt','Shift').replace('Leertaste','Space'))
    let hint=b.querySelector('kbd')
    if(!hint){hint=tag('kbd','');b.append(' ',hint)}
    hint.textContent=keys
  }
  for(const b of dialog.querySelectorAll<HTMLButtonElement>('.reader-replies [data-draft]')) {
    b.disabled=!isLive()
    b.title=[b.getAttribute('aria-label'),b.disabled?draftOnly:''].filter(Boolean).join(' · ')
  }
  el('detailBarNote').textContent=isLive()?'':'Antworten und Weiterleiten sind nur mit verbundenem Outlook möglich.'
  const follow=el('detailBar').querySelector<HTMLButtonElement>('[data-act=followUp]')!
  follow.hidden=mail.status!=='Warten'
  const focus=el('detailBar').querySelector<HTMLButtonElement>('[data-act=focus]')!
  focus.setAttribute('aria-pressed',String(hasFocus(mail)))
}
function initDetailBar() {
  el('readerPrev').onclick=()=>stepReader(-1)
  el('readerNext').onclick=()=>stepReader(1)
  const bar=el('detailBar')
  const edit=(field:'snoozeUntil'|'followUp'|'note',from?:HTMLElement)=>{if(selected)views.editDetailField(selected.id,field,from)}
  const act=(name:string,from?:HTMLElement)=>{
    if(!selected)return
    if(name==='focus')void toggleFocus([selected.id]).catch(e=>notify('Aktion fehlgeschlagen: '+errorText(e)))
    else if(name==='case')cases?.openAssign([selected.id])
    else edit(name as 'snoozeUntil'|'followUp'|'note',from)
  }
  for(const b of bar.querySelectorAll<HTMLButtonElement>('button[data-act]'))b.onclick=()=>act(b.dataset.act!,b)
  dialog.addEventListener('keydown',e=>{
    const t=e.target as HTMLElement
    if(e.defaultPrevented||e.isComposing||!selected||t.closest('input,textarea,select,[contenteditable]'))return
    const keys=eventKeys(e)
    if(keys==='Pfeil links'||keys==='Pfeil rechts'){
      e.preventDefault();stepReader(keys==='Pfeil links'?-1:1);return
    }
    const b=Array.from(dialog.querySelectorAll<HTMLButtonElement>('button[data-key]'))
      .find(button=>shortcutFor(button.dataset.key as ShortcutAction)===keys)
    if(!b||b.hidden||b.disabled)return
    if(bar.contains(b))el<HTMLDetailsElement>('readerBoard').open=true
    b.click()
    e.preventDefault()
  })
}
const glyphs={
  note:'<path d="M7 3.5h7.2L19 8.2V20.5H7z"/><path d="M14.2 3.5V8.5H19"/><path d="M10 12.5h5M10 16h5"/>',
  link:'<path d="M10 14.2 14.2 10"/><path d="M8.6 16.2 7.2 17.6a3.1 3.1 0 0 1-4.4-4.4l1.4-1.4"/><path d="M15.4 7.8 16.8 6.4a3.1 3.1 0 0 1 4.4 4.4l-1.4 1.4"/>',
  sentence:'<path d="M5 8h14M5 12h8M5 16h14"/><path d="M15.2 10.6h4.2v3.2h-4.2z"/>',
}
function iconButton(label:string,glyph:string,run:()=>void){
  const node=tag('button','')
  node.type='button'
  node.className='icon-button'
  node.title=label
  node.setAttribute('aria-label',label)
  node.innerHTML='<svg viewBox="0 0 24 24" aria-hidden="true" focusable="false" fill="none" stroke="currentColor" stroke-width="1.75" stroke-linecap="round" stroke-linejoin="round">'+glyph+'</svg>'
  node.onclick=run
  return node
}
let noting=false
function fillCapacities(mail:Mail){
  let box=document.getElementById('capacitiesMail')
  if(!box){
    box=tag('section','')
    box.id='capacitiesMail'
    box.className='detail-bar'
    box.setAttribute('aria-label','Capacities')
    el('detailBar').after(box)
  }
  box.replaceChildren()
  box.hidden=!isLive()
  if(!isLive())return
  const saved=capacitiesMailRecord(mail.id)
  const noteLabel=saved.noteId?'Notiz in Capacities vorhanden':'Als Notiz in Capacities'
  const note=iconButton(noteLabel,glyphs.note,()=>void publishMailNote(mail))
  if(saved.noteId)note.setAttribute('aria-pressed','true')
  box.append(note)
  if(saved.noteId&&capacitiesWebLinks(mail.body||'').length)box.append(iconButton('Links in Capacities übernehmen',glyphs.link,()=>void publishMailLinks(mail)))
  const atom=iconButton('Satz als atomare Notiz',glyphs.sentence,()=>void publishAtom(mail))
  atom.onmousedown=event=>event.preventDefault()
  box.append(atom)
}
async function publishMailNote(mail:Mail){
  if(noting)return
  const token=capacitiesToken()
  if(!token){notify('Bitte den Capacities-Token unter Outlook und lokale KI eintragen.');return}
  const saved=capacitiesMailRecord(mail.id)
  const view=mail as typeof mail & {isSent?:boolean;recipients?:string}
  const who=view.isSent?view.recipients||mail.sender:mail.sender
  const stamp=capacitiesStamp([mail.subject||'',mail.body||'',mail.note||''])
  if(saved.noteId){
    if(saved.stamp===stamp){notify('Diese Mail ist schon eine Notiz in Capacities.');return}
    noting=true
    try{
      await saveMailAsNote(token,{noteId:saved.noteId,markdown:'',title:mail.subject||'(ohne Betreff)',supplement:capacitiesSupplement(mail)})
      saveCapacitiesMail(mail.id,{...saved,stamp})
      notify('Nachtrag an die Capacities-Notiz angehängt.')
      if(selected?.id===mail.id)fillCapacities(mail)
    }catch(error){notify('Capacities: '+errorText(error))}
    finally{noting=false}
    return
  }
  noting=true
  try{
    const same=(a:string,b:string)=>a.localeCompare(b,'de',{sensitivity:'base'})===0
    const project=caseNames(mail).map(name=>loadCases().find(c=>same(c.name,name))??allCases(mails).find(c=>same(c.name,name))).find(entry=>entry?.capacitiesId)
    const result=await saveMailAsNote(token,{markdown:capacitiesNoteMarkdown(view),title:mail.subject||'(ohne Betreff)',mailId:mail.id,personName:capacitiesPersonName(who),personAddress:capacitiesPersonAddress(who),projectId:project?.capacitiesId})
    saveCapacitiesMail(mail.id,{...saved,noteId:result.noteId,personId:result.personId||saved.personId,stamp})
    notify(result.reused?'Diese Mail ist schon eine Notiz in Capacities.':'Mail als Notiz in Capacities angelegt.')
    if(selected?.id===mail.id)fillCapacities(mail)
  }catch(error){
    if(error instanceof CapacitiesSyncError&&error.kept){
      saveCapacitiesMail(mail.id,{...capacitiesMailRecord(mail.id),noteId:error.kept.noteId,personId:error.kept.personId,stamp})
      if(selected?.id===mail.id)fillCapacities(mail)
    }
    notify('Capacities: '+errorText(error))
  }finally{noting=false}
}
async function publishMailLinks(mail:Mail){
  if(noting)return
  const token=capacitiesToken()
  if(!token){notify('Bitte den Capacities-Token unter Outlook und lokale KI eintragen.');return}
  const saved=capacitiesMailRecord(mail.id)
  if(!saved.noteId){notify('Bitte die Mail zuerst als Notiz übernehmen.');return}
  const urls=capacitiesWebLinks(mail.body||'')
  if(urls.every(url=>saved.links?.[url])){notify('Diese Links sind schon in Capacities.');return}
  noting=true
  try{
    const result=await saveMailLinks(token,{noteId:saved.noteId,urls,known:saved.links})
    saveCapacitiesMail(mail.id,{...saved,links:result.links})
    notify('Links in Capacities übernommen.')
  }catch(error){notify('Capacities: '+errorText(error))}
  finally{noting=false}
}
async function publishAtom(mail:Mail){
  if(noting)return
  const token=capacitiesToken()
  if(!token){notify('Bitte den Capacities-Token unter Outlook und lokale KI eintragen.');return}
  const selection=document.getSelection()
  const sentence=selection&&el('body').contains(selection.anchorNode)?selection.toString().trim():''
  if(!sentence){notify('Bitte zuerst einen Satz im Mailtext markieren.');return}
  const saved=capacitiesMailRecord(mail.id)
  if(saved.atoms?.[sentence]){notify('Dieser Satz ist schon eine atomare Notiz.');return}
  noting=true
  try{
    const result=await saveAtomicNote(token,{sentence,subject:mail.subject,body:mail.body})
    saveCapacitiesMail(mail.id,{...saved,atoms:{...saved.atoms,[sentence]:result.id}})
    notify('Satz als atomare Notiz angelegt.')
  }catch(error){notify('Capacities: '+errorText(error))}
  finally{noting=false}
}
function showTasks(mail:Mail) {
  renderMailTasks(el('tasks'),mail,{cases:()=>allCases(mails),canAssign:hasMailbox,confirm:(question,label)=>ask(dialog,question,label),
    assign:(m,name)=>assignCase([m.id],name,true),marker:undoMarker,undoIfLatest,afterUndo,
    refresh:()=>{for(const m of mails)restoreAnalysis(m);if(selected)selected=mails.find(m=>m.id===selected!.id)||selected;window.dispatchEvent(new Event('kanban-analysis'))}})
}
window.addEventListener('kanban-analysis',()=>{if(selected&&dialog.open)showTasks(selected)})
function fillReaderFiles(rows:Mail[],hasCase:boolean) {
  const list=el('readerFileRows')
  list.replaceChildren()
  for(const row of rows){
    const stamp=Date.parse(row.received||'')
    const source=[row.sender,Number.isFinite(stamp)?detailDate.format(new Date(stamp)):'',row.subject].filter(Boolean).join(' · ')
    for(const name of row.attachments||[]){
      const item=tag('li')
      const jump=tag('button')
      jump.type='button'
      jump.title='Zur Originalmail'
      jump.append(tag('strong',name),tag('small',source))
      jump.onclick=()=>{
        pick(row.id)
        dialog.scrollTop=0
        el('subject').focus({preventScroll:true})
      }
      item.append(jump)
      list.append(item)
    }
  }
  el('readerFiles').hidden=!list.childElementCount
  el('readerFilesTitle').textContent=(hasCase?'Anhänge im Vorgang':'Anhänge der Unterhaltung')+' · '+list.childElementCount
}
function fillHistory(mail:Mail) {
  const history=el('readerHistoryRows')
  const expanded=new Set(Array.from(history.querySelectorAll('details[open]'),row=>row.id))
  const names=caseNames(mail)
  const related=new Set(names.flatMap(name=>caseMails(mails,name)))
  const before=Date.parse(mail.received||'')
  const rows=mails.filter(row=>row.id===mail.id || related.has(row) ||
    Boolean(mail.conversationId && row.conversationId===mail.conversationId))
    .sort((a,b)=>(Date.parse(b.received||'')||0)-(Date.parse(a.received||'')||0))
  fillReaderFiles(rows,names.length>0)
  const earlier=rows.filter(row=>row.id!==mail.id && Date.parse(row.received||'')<before)
  history.replaceChildren()
  el('readerHistory').hidden=!earlier.length
  if(!earlier.length)return
  el('readerHistoryTitle').textContent=(names.length?'Vorgangsverlauf':'Unterhaltungsverlauf')+' · '+earlier.length+(earlier.length===1?' Nachricht':' Nachrichten')
  for(const row of earlier){
    const entry=tag('details')
    entry.id='reader-history-'+row.id
    entry.open=expanded.has(entry.id)
    const summary=tag('summary')
    summary.append(tag('span',row.subject||'(ohne Betreff)'),tag('small',[row.sender,detailDate.format(new Date(row.received!))].filter(Boolean).join(' · ')))
    entry.append(summary,tag('p',row.body||'Kein Nachrichtentext verfügbar.'))
    history.append(entry)
  }
}
function fillDetail(mail:Mail) {
  const version=++suggestionVersion
  correspondence?.detail(mail.id,el('detailActions'))
  el('openOriginal').hidden=!isLive()
  el('openError').textContent=''
  el('subject').textContent=mail.subject||'(ohne Betreff)'
  const view=mail as typeof mail & {isSent?:boolean;recipients?:string}
  const person=(view.isSent?view.recipients:mail.sender)||'(unbekannt)'
  el('from').textContent=view.isSent?'An '+person:person
  el('readerRecipient').textContent=view.isSent?(mail.sender?'Von '+mail.sender:''):(view.recipients?'An '+view.recipients:'')
  const names=person.replace(/^(?:(?:Dr|Prof)\.\s*)+/i,'').trim().split(/\s+/)
  el('readerAvatar').textContent=(names[0][0]+(names.length>1?names[names.length-1][0]:'')).toLocaleUpperCase('de')
  el('readerFolder').textContent=caseNames(mail).join(' · ')||mail.folder
  el('readerStatus').textContent=mail.status
  fillHistory(mail)
  const date=el<HTMLTimeElement>('readerDate')
  const timestamp=Date.parse(mail.received||'')
  date.dateTime=Number.isFinite(timestamp)?new Date(timestamp).toISOString():''
  date.textContent=date.dateTime?detailDate.format(new Date(timestamp)):''
  el('readerTags').replaceChildren(...mail.tags.map(name=>tag('span',name)))
  el('body').textContent=mail.body
  const actions=el('readerAiActions')
  actions.replaceChildren()
  if(isLive()&&localAiEnabled())readerActions(actions,el('body'),mail.body,async()=>{
    const raw=await service!.invoke<string>('outlook_body',{id:mail.id,folder:mail.folderId})
    const data=JSON.parse(raw)
    if(typeof data?.text!=='string')throw new Error('Nachrichtentext fehlt.')
    return data.text
  },()=>version===suggestionVersion&&dialog.open&&isLive(),runMailAction)
  const files=el('attachments')
  files.replaceChildren()
  if(mail.attachments.length){
    const list=tag('ul','');list.append(...mail.attachments.map(name=>tag('li',name)))
    files.append(tag('strong','Anhänge'),list)
    if(isLive()){
      const open=tag('button','Anhänge in Outlook ansehen')
      open.onclick=()=>void openOriginal(mail);files.append(open)
    }
  }
  el<HTMLSelectElement>('status').value=mail.status
  el<HTMLSelectElement>('folder').value=mail.folderId||mail.folder
  el('replyActions').hidden=!isLive()
  fillDetailBar(mail)
  fillOptions(el('draftSnippet'),[{id:'',label:'Ohne Textbaustein'},...textSnippets('follow_up').map(s=>({id:s.body,label:s.label}))])
  el('rejectSuggestion')?.remove()
  const result=el('suggestionResult'), accept=el<HTMLButtonElement>('applySuggestion')
  result.textContent='';accept.hidden=true
  const choices=learnerFolders().filter(f=>f.id!==(mail.folderId||mail.folder)).map(f=>f.path)
  renderAnalysis(el('analysis'),mail,choices,isLive()?(text:string)=>draft(mail,'reply',text):undefined,
    async(tags:string[])=>{await change([mail.id],{kind:'tags',value:tags})})
  showTasks(mail)
  renderCaseSteps(el('caseSteps'),mail,{cases:()=>allCases(mails),canCompose:isLive,compose:composeMail,mailAction:availableMailAction})
  fillCapacities(mail)
  renderSimilar(el('similar'),mail,{mails:()=>mails,open:pick})
  const suggest=el<HTMLButtonElement>('suggestFolder')
  suggest.disabled=false
  currentSuggestion=async(apply:boolean)=>{
    suggest.disabled=true;accept.hidden=true;el('rejectSuggestion')?.remove()
    result.textContent='Ablagevorschlag wird ermittelt …'
    try {
      const hint=await suggestFolder(mail,choices)
      if(version!==suggestionVersion||!dialog.open)return
      const dest=folders.find(f=>f.path===hint.folder)
      result.textContent=hint.reason
      if(dest) {
        accept.hidden=false;accept.textContent='In „'+dest.path+'“ ablegen'
        const reject=tag('button','Unpassend');reject.id='rejectSuggestion'
        reject.onclick=()=>{rejectSuggestion(mail,dest.path);accept.hidden=true;reject.remove();result.textContent='Vorschlag verworfen.'}
        accept.after(reject)
        accept.onclick=()=>void change([mail.id],{kind:'move',value:dest.id})
        if(apply)await change([mail.id],{kind:'move',value:dest.id})
      }
    } catch(e) {if(version===suggestionVersion)result.textContent=errorText(e)}
    finally {if(version===suggestionVersion)suggest.disabled=false}
  }
  suggest.onclick=()=>void currentSuggestion?.(false)
}
function readerTargets(){
  const targets=new Map<string,HTMLElement>()
  for(const node of document.querySelectorAll<HTMLElement>('#board .lane:not(.folded) [data-view-id], #board .lane:not(.folded) details[open] [data-thread-mail]')){
    const id=node.dataset.viewId||node.dataset.threadMail!
    if(!targets.has(id))targets.set(id,node)
  }
  return targets
}
function stepReader(offset:number){
  if(!selected)return
  const ids=[...readerTargets().keys()],index=ids.indexOf(selected.id)
  if(index>=0&&ids[index+offset]){
    pick(ids[index+offset]);dialog.scrollTop=0;el('subject').focus({preventScroll:true})
  }
}
function updateReaderPosition(id:string){
  const ids=[...readerTargets().keys()],index=ids.indexOf(id)
  el('readerNav').hidden=index<0
  el('readerPosition').textContent=index<0?'':(index+1)+' von '+ids.length
  el<HTMLButtonElement>('readerPrev').disabled=index<=0
  el<HTMLButtonElement>('readerNext').disabled=index<0||index===ids.length-1
}
function pick(id:string) {
  const m=mails.find(row=>row.id===id)
  if(!m)return
  if(!dialog.open || selected?.id!==m.id){
    el('readerHistoryRows').replaceChildren()
    el<HTMLDetailsElement>('readerHistory').open=false
    el<HTMLDetailsElement>('readerFiles').open=false
    el<HTMLDetailsElement>('readerBoard').open=false
  }
  selected=m;fillDetail(m);updateReaderPosition(id)
  if(!dialog.open)dialog.showModal()
}
function makeCard(mail:Mail,config:Record<string,unknown>,hint?:string,caseStates:readonly CaseState[]=[]) {
  const suggestion=caseSuggest?.suggestionFor(mail)
  const card=tag('button','')
  card.className='card';card.id='mail-'+mail.id;card.draggable=true
  card.ondragstart=e=>e.dataTransfer?.setData('application/x-mailboard-item',mail.id)
  try{renderCardContent(card,mail,config,hint,caseStates,suggestion)}
  catch(error){
    // Eine Karte mit unlesbaren Daten darf das übrige Board nicht verhindern.
    console.error(error)
    card.classList.add('card-broken');card.replaceChildren('Karte konnte nicht angezeigt werden')
  }
  card.onclick=()=>pick(mail.id)
  views.bindCard(card,mail.id)
  return card
}
function renderFolderNav(focusPin?:string) {
  const nav=el('folders')
  nav.replaceChildren()
  if(!hasMailbox())return
  const mailboxKey=folderPinScope(activeTransport==='server-demo'?'server-demo':mailbox,folders)
  const pins=readFolderPins(mailboxKey)
  const choices=[{id:'',path:'Alle Mails',name:'Alle Mails'},
    ...folders.filter(f=>pins.has(f.id)),...folders.filter(f=>!pins.has(f.id))]
  for(const f of choices) {
    const btn=tag('button',''),name=tag('span',f.path||f.name)
    name.className='folder-name';btn.append(name)
    btn.dataset.folderId=f.id
    btn.title=btn.textContent||f.path
    if(!isLive() || !scope || scope===f.id)btn.append(tag('b',String(mails.filter(m=>!f.id||(isLive()?m.folderId:m.folder)===f.id).length)))
    btn.setAttribute('aria-pressed',String(scope===f.id))
    btn.onclick=()=>{
      if(isLive())void exclusive(()=>refresh(f.id))
      else {scope=f.id;views.resetSelection();render();nav.querySelector<HTMLElement>('button[aria-pressed=true]:not(.folder-pin)')?.focus()}
    }
    if(!f.id){nav.append(btn);continue}
    dropZone(btn,ids=>void change(ids,{kind:'move',value:f.id}))
    const row=tag('div','')
    row.className='folder-row'
    const pinned=pins.has(f.id)
    const pin=tag('button',pinned?'★':'☆')
    pin.className='folder-pin'
    pin.title=pinned?'Anheftung lösen für '+btn.title:btn.title+' anheften'
    pin.setAttribute('aria-label','Ordner anheften')
    pin.setAttribute('aria-description',btn.title)
    pin.setAttribute('aria-pressed',String(pinned))
    pin.onclick=event=>{
      event.stopPropagation()
      if(!setFolderPinned(mailboxKey,f.id,!pinned))notify('Die angehefteten Ordner gelten nur für diese Sitzung.')
      renderFolderNav(f.id)
    }
    row.append(btn,pin)
    nav.append(row)
    if(focusPin===f.id)pin.focus()
  }
}
function syncSaveView() {
  el<HTMLButtonElement>('saveView').hidden=!search.value.trim() || !!semantic?.active()
}
function demoArchiveFolder() {
  const path=getArchiveScope()
  return path?demoFolders.find(folder=>folder.path===path || folder.name===path)?.name:undefined
}
let refreshQuickEditor=()=>{}
async function applyQuickStep(id:string) {
  const step=loadQuickSteps().find(item=>item.id===id)
  if(!step)return
  const todo=mails.filter(mail=>views.selection().includes(mail.id))
  if(!todo.length){showToast('Zuerst eine Karte auswählen.');return}
  if(!hasMailbox())return
  const patch=compileQuickStep(step,localDay())
  const liveArchive=isLive()?archiveFolder(false):undefined
  const archiving=todo.filter(mail=>isLive()?isInInbox(mail):mail.folder==='Posteingang')
  if(isLive() && patch.archive && liveArchive && archiving.length){
    const label=todo.length===1?'„'+todo[0].subject+'“':todo.length+' Mails'
    let question=patch.status==='Erledigt'
      ?label+' als erledigt markieren und '+archiving.length+' aus dem Posteingang nach „'+(liveArchive.path||liveArchive.name)+'“ archivieren?'
      :archiving.length+(archiving.length===1?' Mail':' Mails')+' aus dem Posteingang nach „'+(liveArchive.path||liveArchive.name)+'“ archivieren?'
    const needsAllow=!mayMove()
    if(needsAllow)question='Das Board darf noch keine Mails in Outlook verschieben. Jetzt erlauben und '+question
    if(!await confirmMove(question,needsAllow?'Erlauben und verschieben':'Verschieben'))return
    if(needsAllow){
      updateConfig({allow_move:true})
      const toggle=document.querySelector<HTMLInputElement>('#allowMove')
      if(toggle)toggle.checked=true
    }
  }
  const skippedText=(skipped:boolean)=>skipped?step.name+'. Nicht archiviert, kein Archivziel.':step.name
  if(!isLive()){
    let skipped=false
    const events:Counter[]=[]
    changeDemo(()=>{
      const target=demoArchiveFolder()
      for(const mail of todo){
        const inInbox=mail.folder==='Posteingang'
        if(archiveSkipReason(patch,{inInbox,archiveFolder:target}))skipped=true
        const next=applyPatch(mail,patch,{inInbox,archiveFolder:target,focusTag:FOCUS_TAG})
        mail.status=next.status
        mail.folder=next.folder
        mail.tags=next.tags
        mail.followUp=next.followUp
        mail.snoozeUntil=next.snoozeUntil
        mail.note=next.note
        if(patch.followUp)events.push('followed_up')
        if(patch.snoozeUntil)events.push('snoozed')
      }
    },events,step.name)
    showToast(skippedText(skipped),undoThisStep())
    return
  }
  if(busy){notify('Das Board ist gerade beschäftigt. Bitte gleich noch einmal versuchen.');return}
  let skipped=false
  await exclusive(async()=>{
    mutationVersion++
    const before=undoMarker()
    await service!.writeBatch(async()=>{
      const batch=service!.begin(step.name)
      const errors:string[]=[]
      let succeeded=0
      for(const mail of todo){
        try{
          if(!mail.folderId)throw new Error('Quellordner fehlt. Bitte Outlook aktualisieren.')
          const inInbox=isInInbox(mail)
          const target=liveArchive && (liveArchive.path||liveArchive.name||liveArchive.id)
          if(archiveSkipReason(patch,{inInbox,archiveFolder:target}))skipped=true
          if(patch.status && needsStatus(mail,patch.status)){
            await service!.status(batch,mail.id,mail.folderId,patch.status)
            mail.status=patch.status
            mail.hasStatus=true
          }
          if(patch.followUp!==undefined){
            await service!.field(batch,mail.id,mail.folderId,'followUp',patch.followUp)
            mail.followUp=patch.followUp
            cockpit.record('followed_up')
          }
          if(patch.snoozeUntil!==undefined){
            await service!.field(batch,mail.id,mail.folderId,'snoozeUntil',patch.snoozeUntil)
            mail.snoozeUntil=patch.snoozeUntil
            cockpit.record('snoozed')
          }
          if(patch.note!==undefined){
            await service!.field(batch,mail.id,mail.folderId,'note',patch.note)
            mail.note=patch.note
          }
          if(patch.focus!==undefined){
            const wanted=applyPatch(mail,{focus:patch.focus},{inInbox:false,focusTag:FOCUS_TAG}).tags
            mail.tags=await service!.tags(batch,mail.id,mail.folderId,mail.tags,wanted)
          }
          if(patch.archive && inInbox && liveArchive){
            await service!.move(batch,mail.id,mail.folderId,liveArchive.id,false)
            mails=mails.filter(item=>item!==mail)
          }
          succeeded++
        }catch(error){errors.push(errorText(error))}
      }
      render()
      try{await refresh()}catch(error){errors.push('Aktualisieren: '+errorText(error))}
      const extra=skipped?' Nicht archiviert, kein Archivziel.':''
      if(errors.length)notify(succeeded+' von '+todo.length+' geändert.'+extra+' '+errors.join(' · '))
      else if(undoMarker()!==before){notify('');showToast(step.name+extra,undoThisStep())}
      else{notify('');showToast(step.name+extra+' (in Outlook war das schon so)')}
    })
  })
}
function saveCurrentView() {
  const error=el('saveViewError')
  const result=rememberView(loadSavedViews(),el<HTMLInputElement>('saveViewName').value,search.value)
  if(!result.ok){error.textContent=result.reason;notify(result.reason);return}
  if(!saveSavedViews(result.views)){error.textContent='Die Sicht konnte nicht gespeichert werden.';notify(error.textContent);return}
  error.textContent=''
  notify('')
  el<HTMLDialogElement>('saveViewDialog').close()
  showToast('Sicht gemerkt.')
  render()
}
function render(keepReadingCard=false) {
  syncSearchChips()
  syncSaveView()
  const restorePlace=views.rememberPlace(keepReadingCard)
  const archiveButton=el<HTMLButtonElement>('archiveDone')
  if(archiveButton){
    const candidates=archiveCandidates()
    archiveButton.hidden=!candidates.length
    archiveButton.textContent=candidates.length+' Erledigte ins Archiv'
    archiveButton.onclick=()=>{const f=archiveFolder();if(f)void change(candidates.map(m=>m.id),{kind:'move',value:f.id})}
  }
  renderFolderNav()
  setup?.refresh()
  cockpit?.refresh()
  triage?.refresh()
  cases?.refresh()
  caseSuggest?.refresh()
  calendarView?.refresh()
  views.sync(mails)
  const operators=boardFilterUsesOperators(!!semantic?.active())
  const visible=views.filter(mails.filter(m=>(isLive()||!scope||m.folder===scope)&&(operators?matchesSearch(m,search.value,{today:localDay(),triageAt:lastTriage(isLive())}):semantic?.active()?semantic.matches(m):matchesQuery(m,search.value))))
  el('mailContext').textContent=!hasMailbox()?'Outlook-Postfach':isLive()?(activeTransport==='server-demo'?'Beispielpostfach · ':'Outlook · ')+(scope==='__backlog'?'Aufräumen':folders.find(f=>f.id===scope)?.name||'Alle Mails'):scope||'Alle Mails'
  if(currentView()==='board')el('title').textContent=el('mailContext').textContent
  semantic?.sync()
  el('summary').textContent=!hasMailbox()?'':views.summary(visible.length,mails.length,search.value,scope==='__backlog'?'Aufräumen':folders.find(f=>f.id===scope)?.name||scope)+(semantic?.hint()?' · '+semantic.hint():'')
  if(!hasMailbox())el('showIndividual').hidden=true
  const board=el('board');board.replaceChildren()
  board.hidden=el('viewMenu').hidden=!hasMailbox()
  if(!hasMailbox()){controls();return}
  const config=getLegacyConfig()
  const suggest=config.suggestions===false?undefined:trustedFolderBatch(learnerFolders().map(f=>f.path))
  const caseStates:CaseState[]=allCases(mails).filter(c=>!c.closed).map(c=>({name:c.name,tag:caseTag(c.name),...caseProgress(c)}))
  const card=(m:Mail)=>makeCard(m,config,(isLive()?isInInbox(m):m.folder==='Posteingang')?suggest?.(m)?.folder:undefined,caseStates)
  const target=el<HTMLSelectElement>('laneTarget')
  target.replaceChildren(new Option('Spalte wählen …',''))
  for(const status of states) {
    const lane=tag('section','');lane.className='lane';applyLaneColor(lane,status)
    const matches=visible.filter(m=>m.status===status)
    target.add(new Option(status+' · '+matches.length,status))
    const heading=tag('h3','');heading.setAttribute('aria-level','2');heading.append(tag('span',status),tag('b',String(matches.length)))
    lane.append(heading,...views.cards(matches,card,status))
    if(!matches.length){const empty=tag('p','Keine Mails');empty.className='empty';lane.append(empty)}
    views.bindLane(lane,heading,status)
    dropZone(lane,ids=>void setStatus(ids,status))
    board.append(lane)
  }
  controls()
  restorePlace()
  if(dialog.open&&selected)updateReaderPosition(selected.id)
}
async function openOriginal(mail:Mail) {
  if(!isLive())return
  await exclusive(async()=>{await service!.invoke('outlook_open',{id:mail.id,folder:mail.folderId})})
}
/** Öffnet eine neue Mail in Outlook. Der Schreibpunkt bleibt offen. */
function availableMailAction(){return isLive()&&localAiEnabled()?runMailAction:undefined}
async function composeMail(to:string,subject:string,text?:string){
  if(!isLive()||!service){notify('Für einen Outlook-Entwurf zuerst Outlook-Mails laden.');return}
  await exclusive(async()=>{
    const open=()=>service.invoke('outlook_compose',{to,subject,...(text===undefined?{}:{text})})
    if(pythonBoard==='live')await service.writeBatch(open);else await open()
    notify('Entwurf in Outlook geöffnet.')
  })
}
/** Öffnet einen Entwurf in Outlook. Wahr, wenn Outlook ihn geöffnet hat. */
async function draft(mail:Mail,mode:string,text:string) {
  if(!isLive()){notify('Für einen Outlook-Entwurf zuerst Outlook-Mails laden.');return false}
  let opened=false
  await exclusive(async()=>{
    const open=()=>service!.invoke('outlook_draft',{id:mail.id,folder:mail.folderId,mode,text})
    if(pythonBoard==='live')await service!.writeBatch(open);else await open()
    opened=true;notify('Entwurf in Outlook geöffnet.')
  })
  return opened
}
async function reloadFolders() {
  reloadPending=false
  if(!isLive()||!service)return
  if(busy){reloadPending=true;return}
  await exclusive(async()=>{
    const list=await service.json<Folder[]>('outlook_folders')
    folders=list
    await refresh(list.some(f=>f.id===scope)?scope:'')
    const note=omittedFolderNote(list)
    if(note) notify(mails.length+' Mails geladen. '+note)
  })
}
async function start() {
  demoMails=structuredClone(demo).map((m,i)=>({...m,...demoExtras(m.id),received:new Date(Date.now()-(m.status==='Warten'?Math.min(demoAgesHours[i%demoAgesHours.length],48):demoAgesHours[i%demoAgesHours.length])*3600000).toISOString()}));loadDemo()
  views=new BoardViews({render,open:pick,scopeIdentity:()=>mailbox+':'+scope,inboxId:()=>folders.find(f=>f.isInbox)?.id||'Posteingang',changeStatus:(ids,value)=>setStatus(ids,value),
    moveToFolder:(ids,index)=>{
      const buttons=el('folders').querySelectorAll<HTMLButtonElement>('[data-folder-id]:not([data-folder-id=""])')
      const target=buttons[index]?.dataset.folderId
      return target?change(ids,{kind:'move',value:target}):Promise.resolve()
    },
    dropInFolder:async(ids,folder,status)=>{
      const outcome=await applyChange(ids,{kind:'move',value:folder,status})
      if(status==='Warten'&&outcome==='recorded')await offerFollowUp(ids)
    },
    clearScope:()=>{if(!isLive())scope=''},hasScope:()=>!isLive() && !!scope,
    openOriginal:async id=>{if(!isLive()){pick(id);return}const mail=mails.find(m=>m.id===id);if(mail)await openOriginal(mail)},
    acceptSuggestion:async id=>{pick(id);await currentSuggestion?.(true)},
    reply:async(id,all)=>{const mail=mails.find(m=>m.id===id);if(mail)await draft(mail,all?'reply-all':'reply','')},
    setField:(id,field,value)=>change([id],{kind:field,value}),setTags:(id,_previous,value)=>change([id],{kind:'tags',value}),
    toggleFocus,
    assignCase:ids=>cases?.openAssign(ids),
    caseSuggestion:id=>{const m=mails.find(x=>x.id===id);return m&&caseSuggest?caseSuggest.suggestionFor(m):undefined},
    runQuickStep:id=>{void applyQuickStep(id)}})
  let previousScope=''
  const overdueDays=()=>Number(getLegacyConfig().overdue_days??5)
  const assign=async(ids:string[],name:string,on:boolean)=>{await assignCase(ids,name,on)}
  // Lokale Planungsdaten (Routinen, Vorgänge) ändern Banner, Seitenleiste und offene Dialoge.
  document.addEventListener('mailboard:planning',()=>render())
  const toggleItem=toggleCaseItem
  initTabs()
  const board=el('board'),laneTarget=el<HTMLSelectElement>('laneTarget')
  const syncLaneJump=()=>{el('laneJump').hidden=!board.clientWidth||board.scrollWidth<=board.clientWidth+1}
  new ResizeObserver(syncLaneJump).observe(board)
  new MutationObserver(syncLaneJump).observe(board,{childList:true})
  laneTarget.onchange=()=>{
    const lane=Array.from(board.querySelectorAll<HTMLElement>('.lane')).find(node=>node.dataset.status===laneTarget.value)
    lane?.scrollIntoView({block:'nearest',inline:'start'})
    lane?.querySelector<HTMLButtonElement>('.column-toggle')?.focus({preventScroll:true})
    laneTarget.value=''
  }
  document.addEventListener('mailboard:view',()=>{
    if(currentView()==='board'&&folderHistory.renderOnReturn){
      folderHistory.renderOnReturn=false
      render(true)
    }
  })
  initNavToggle()
  initTheme()
  setup=initSetup({mailbox:()=>mailbox,folders:()=>isLive()?folders as SetupFolder[]:[],learnerFolders,inbox:()=>isLive()?mails.filter(m=>m.id&&m.folderId&&isInInbox(m)) as OffBoardMail[]:[],service:()=>isLive()?service:undefined,
    confirm:(question,label)=>ask(document.body,question,label),
    moveMails:async(list,target,moved)=>{
      if(busy)return 'Das Board ist gerade beschäftigt. Bitte gleich noch einmal versuchen.'
      let problem=''
      await change(list.map(m=>m.id),{kind:'move',value:target,moved,failed:text=>{problem=text},
        offBoard:list.map(m=>({...m,folder:folders.find(f=>f.id===m.folderId)?.name??'',status:'Offen',tags:[],attachments:[]}))})
      return problem
    },
    exclusive:async action=>{
      if(busy)return 'Das Board ist gerade beschäftigt. Bitte gleich noch einmal versuchen.'
      let problem=''
      await exclusive(()=>action().catch(e=>{problem=errorText(e);throw e}))
      return problem
    },
    undoStep:undoThisStep,
    afterUndo,
    review:(list,onClose)=>cockpit.openCleanup(list,onClose)})
  el('setupOpen').onclick=()=>setup?.open()
  const calendar=calendarView=initCalendar({getMails:()=>mails,routines:loadRoutines,cases:()=>allCases(mails),onPick:pick,canPlan:hasMailbox,
    plan:(id,field,day)=>change([id],{kind:field,value:day}),markRoutine,toggleItem,
    openCase:name=>cases?.open(name)})
  let publishing=false
  cases=initCases({getMails:()=>mails,selection:()=>views.selection(),canAssign:hasMailbox,assign,onPick:pick,showOnBoard:name=>views.showTag(caseTag(name)),
    canCompose:isLive,compose:composeMail,mailAction:availableMailAction,canPublish:isLive,publish:async name=>{
      if(publishing)return
      publishing=true
      try{
        const token=capacitiesToken()
        if(!token){notify('Bitte den Capacities-Token unter Outlook und lokale KI eintragen.');return}
        const same=(a:string,b:string)=>a.localeCompare(b,'de',{sensitivity:'base'})===0
        const entry=loadCases().find(c=>same(c.name,name))??allCases(mails).find(c=>same(c.name,name))
        if(!entry)return
        const rows=caseMails(mails,name).map(m=>{
          const view=m as typeof m & {isSent?:boolean;recipients?:string}
          return {subject:view.subject,sender:view.sender,status:view.status,isSent:view.isSent,recipients:view.recipients}
        })
        const remember=(result:{pageId:string;tasks:{itemId:string;capacitiesId:string}[]})=>updateCase(name,current=>({...current,capacitiesId:result.pageId,items:current.items.map(item=>{
          const id=result.tasks.find(t=>t.itemId===item.id)?.capacitiesId
          return id?{...item,capacitiesId:id}:item
        })}),entry)
        try{
          const result=await syncCaseToCapacities(token,{pageId:entry.capacitiesId,markdown:capacitiesPageMarkdown(entry,rows),
            tasks:entry.items.map(item=>({itemId:item.id,title:item.text,done:item.done,due:item.due,capacitiesId:item.capacitiesId}))})
          remember(result)
          notify(result.createdPage?(result.pageStructure==='RootPage'?'Vorgang in Capacities angelegt.':'Projekt in Capacities angelegt.'):'Aufgaben in Capacities aktualisiert.')
        }catch(error){
          if(error instanceof CapacitiesSyncError && error.partial)remember(error.partial)
          notify('Capacities: '+errorText(error))
        }
      }finally{publishing=false}
    }})
  caseSuggest=initCaseSuggest({mails:()=>mails,cases:()=>allCases(mails),selection:()=>views.selection(),assign:(id,name)=>assignCase([id],name,true),afterUndo,render})
  const runRoutine=(action:RoutineAction)=>{
    switch(action){
      case 'triage':triage?.start();break
      case 'hygiene':cockpit.openPage('hygiene');break
      case 'week':cockpit.openPage('week');break
      case 'cleanup':cockpit.openCleanup();break
      case 'unanswered':void correspondence.show();break
      case 'calendar':calendar.open();break
      case 'cases':cases?.open();break
    }
  }
  const routines=initRoutines({run:runRoutine})
  triage=initTriage({getMails:()=>mails,isLive,hasMailbox,overdueDays,views,render,onPick:pick,
    enter:()=>{
      const source=mailbox,previous=scope
      if(source==='demo')scope=''
      return ()=>{if(source==='demo'&&mailbox==='demo')scope=previous}
    },
    routines:loadRoutines,markRoutine:id=>markRoutine(id),runRoutine:r=>runRoutine(r.action||''),
    cases:()=>allCases(mails),toggleItem,
    vips:()=>{const raw=getLegacyConfig().vip_senders;return Array.isArray(raw)?raw.filter((item):item is string=>typeof item==='string'):[]},
    adoptFocus:id=>{void change([id],{kind:'tags',value:[],tagsFor:m=>withTag(m.tags,FOCUS_TAG,true)})},
    dismissFocus:id=>{skipFocus(id,localDay());render()}})
  cockpit=initCockpit({getMails:()=>mails,isLive,hasMailbox,onPick:pick,
    startTriage:()=>triage?.start(),triageActive:()=>!!triage?.active,routines:loadRoutines,
    openCalendar:()=>calendar.open(),setupProgress:()=>setup?.progress()??'',openSetup:()=>setup?.open(),markRoutine:id=>markRoutine(id),showFocus:key=>views.showFocus(key),showOverdue:()=>views.showSplit('overdue'),
    // Vorgegebene Mailliste (E7): Mails außerhalb des Boards, Ordner der verschobenen Mails für die Durchsicht nachziehen.
    onStatus:(ids,status,rows)=>setStatus(ids,status,{offBoard:rows as Mail[]|undefined}),
    onFolder:(ids,target,rows)=>change(ids,{kind:'move',value:target,offBoard:rows as Mail[]|undefined,
      moved:rows&&(id=>{const row=rows.find(m=>m.id===id);if(row){row.folderId=target;row.folder=folders.find(f=>f.id===target)?.name??row.folder}})}),
    getFolders:()=>folders,getSuggestionFolders:learnerFolders,onUndo:async()=>{await undo()},
    closeBacklog:async()=>{
      if(!isLive()){scope=previousScope;render();return}
      if(scope==='__backlog')await exclusive(()=>refresh(previousScope))
    },
    loadBacklog:async()=>{
      if(!hasMailbox())return false
      if(scope!=='__backlog')previousScope=scope
      if(!isLive()){scope='';views.reset();render();return true}
      let loaded=false
      await exclusive(async()=>{await refresh('__backlog');loaded=true})
      return loaded
    }})
  correspondence=initCorrespondence({isLive,hasMailbox,rows:()=>mails,folders:()=>boardFolders(folders,getBoardScope()).map(f=>f.id),
    service,render,resolveReplies:(ids,value)=>change(ids,{kind:'status',value}),busy:()=>busy,offerFollowUp,
    writeBatch:async action=>{if(busy)throw new Error('Eine Outlook-Aktion läuft.');await exclusive(()=>service!.writeBatch(action))},refreshAfterWrite:async()=>{if(isLive())await refresh();else render()},demoOpen:pick,
    trackDemo:rows=>{changeDemo(()=>{for(const row of rows) {
      const existing=demoMails.find(m=>m.id===row.id)
      if(existing)existing.status='Warten'
      else demoMails.push({...row,body:'',folder:'Gesendet',tags:[],attachments:[],status:'Warten'})
    }});void correspondence.refresh()}})
  fillOptions(el('status'),states.map(s=>({id:s,label:s})))
  for(const key of ['status','folder'] as const) {
    const element=el<HTMLSelectElement>(key)
    element.onchange=()=>{if(!selected)return;void (key==='folder'?change([selected.id],{kind:'move',value:element.value}):setStatus([selected.id],element.value))}
  }
  const archiveButton=tag('button','');archiveButton.id='archiveDone';archiveButton.hidden=true;el('workActions').append(archiveButton)
  bindAiBoard(()=>isLive()?mails:[],()=>isLive()?learnerFolders().map(f=>f.path):[])
  const settings=el('aiSettings'),jump=tag('nav',''),parts:Record<string,HTMLElement>={}
  jump.className='settings-jump';jump.setAttribute('aria-label','Abschnitte der Einstellungen')
  for(const [key,title,hint] of [
    ['outlook','Outlook','Wie das Board mit deinem Postfach umgeht.'],['capacities','Capacities','Verbindung für Vorgänge und Mailnotizen.'],['board','Board','Wie viele Mails das Board zeigt und wann es nachfragt.'],
    ['ki','Lokale KI','Sprachmodell und Embeddings laufen auf deinem Rechner. Mailinhalt geht an kein externes Modell.'],
    ['lernen','Lernen','Woraus das Board Ablagevorschläge lernt und wie gut sie treffen.'],['darstellung','Darstellung','Was auf den Karten zu sehen ist.']
  ] as const) {
    const part=document.createElement('section'),head=tag('h3',title),note=tag('p',hint),body=document.createElement('div')
    part.id='settings-'+key;part.className='settings-part';head.id='settings-'+key+'-title';head.tabIndex=-1;note.className='field-hint';part.setAttribute('aria-labelledby',head.id)
    part.hidden=key!=='outlook';part.append(head,note,body);settings.append(part);parts[key]=body
    const link=tag('button',title);link.type='button';link.setAttribute('aria-controls',part.id)
    link.setAttribute('aria-pressed',String(!part.hidden))
    link.onclick=()=>{
      for(const button of jump.querySelectorAll('button')){
        const selected=button===link
        el(button.getAttribute('aria-controls')!).hidden=!selected
        button.setAttribute('aria-pressed',String(selected))
      }
      part.scrollTop=0;head.focus({preventScroll:true})
    }
    jump.append(link)
  }
  settings.prepend(jump)
  renderAiSettings(parts.ki,()=>isLive()?learnerFolders():[],parts.lernen)
  const prefix=tag('input','');prefix.value=String(getLegacyConfig().status_prefix||'Status: ')
  const setPrefix=async()=>{
    if(!prefix.value.trim() || prefix.value.length>128)throw new Error('Bitte ein gültiges Status-Präfix eingeben.')
    if(service)await service.invoke('outlook_prefix',{prefix:prefix.value})
    updateConfig({status_prefix:prefix.value})
  }
  prefix.onchange=()=>void exclusive(setPrefix)
  if(service && prefix.value!=='Status: '){try{await setPrefix()}catch(error){notify(errorText(error))}}
  const toggle=document.createElement('input');toggle.type='checkbox';toggle.id='allowMove'
  toggle.checked=mayMove()
  toggle.onchange=()=>{updateConfig({allow_move:toggle.checked});render()}
  const label=tag('label','');label.append(toggle,' Echte Mails verschieben erlauben')
  const labelPrefix=tag('label','Outlook-Statuspräfix');labelPrefix.append(prefix)
  const tokenInput=document.createElement('input')
  tokenInput.type='password';tokenInput.autocomplete='off';tokenInput.spellcheck=false
  tokenInput.value=capacitiesToken();tokenInput.setAttribute('aria-label','Capacities-Token')
  tokenInput.onchange=()=>{saveCapacitiesToken(tokenInput.value.trim());notify(tokenInput.value.trim()?'Capacities-Token gespeichert.':'Capacities-Token entfernt.')}
  const tokenLabel=tag('label','Capacities-Token');tokenLabel.append(tokenInput)
  const tokenHint=tag('p','Schreibt einen Vorgang als Projekt in Capacities. Fehlt dieser Typ, entsteht eine Seite. Die Checkliste wird zu Aufgaben. Eine Mail wird nur auf Klick zur Notiz, dann mit Text. Hat sich der Text geändert, hängt der nächste Klick einen Nachtrag an. Ein Textfeld Kennung an der Notiz merkt sich die Mail, damit sie wiedergefunden wird. Der Token steht nicht in der Sicherung.')
  tokenHint.className='field-hint'
  const tokenDetails=tag('details','')
  tokenDetails.append(tag('summary','Was wird übertragen?'),tokenHint)
  parts.outlook.append(label,labelPrefix)
  parts.capacities.append(tokenLabel,tokenDetails)
  function boardFieldGroup(title:string) {
    const fieldset=document.createElement('fieldset')
    const fields=document.createElement('div')
    fields.className='settings-field-grid'
    fieldset.append(tag('legend',title),fields)
    parts.board.append(fieldset)
    return fields
  }
  const mailScope=boardFieldGroup('Angezeigte Mails')
  const deadlines=boardFieldGroup('Fristen und Vorschläge')
  for(const [key,caption,fallback,min,max,group] of [
    ['poll_seconds','Aktualisieren · Sekunden',30,0,86400,parts.outlook],['inbox_days','Posteingang · Tage',60,0,36500,mailScope],['done_days','Erledigt · Tage',14,0,36500,mailScope],
    ['sent_days','Gesendet · Tage',14,0,36500,mailScope],['overdue_days','Überfällig ab Werktagen',5,0,36500,deadlines],['follow_up_days','Nachfassen-Vorschlag · Tage',5,1,365,deadlines],['archive_after_days','Archivierung anbieten ab Tagen',7,0,36500,deadlines],['max_items_per_folder','Limit pro Ordner',500,0,5000,mailScope],
    ['preview_chars','Zeichen in der Kartenvorschau',160,0,1500,parts.darstellung]
  ] as const) {
    const input=document.createElement('input');input.type='number';input.min=String(min);input.max=String(max)
    input.value=String(getLegacyConfig()[key]??fallback)
    input.onchange=()=>{if(input.checkValidity() && Number.isInteger(input.valueAsNumber)){updateConfig({[key]:input.valueAsNumber});render()}}
    const l=tag('label',caption);l.append(input);group.append(l)
  }
  const zoomInput=document.createElement('input')
  zoomInput.type='number';zoomInput.min='80';zoomInput.max='160';zoomInput.step='1'
  zoomInput.value=String(views.getZoom())
  zoomInput.setAttribute('aria-label','Board-Skalierung in Prozent')
  zoomInput.onchange=()=>{
    if(zoomInput.checkValidity() && Number.isInteger(zoomInput.valueAsNumber)){
      views.setZoom(zoomInput.valueAsNumber)
      zoomInput.value=String(views.getZoom())
    }else zoomInput.value=String(views.getZoom())
  }
  const zoomLabel=tag('label','Board-Skalierung · Prozent');zoomLabel.append(zoomInput)
  const zoomHint=tag('p','Vergrößert oder verkleinert die Kartenansicht. Erlaubt sind 80 bis 160 Prozent.')
  zoomHint.className='field-hint'
  parts.darstellung.append(zoomLabel,zoomHint)
  for(const [key,caption,min,max,note] of [
    ['case_threshold','Vorgangsvorschlag · Ähnlichkeit ab',0.5,0.99,'Je höher, desto weniger Vorschläge.'],
    ['case_margin','Vorgangsvorschlag · Abstand zum zweitbesten Vorgang',0,0.5,'Je höher, desto eindeutiger muss der Vorschlag sein.']
  ] as const) {
    const input=document.createElement('input');input.type='number';input.min=String(min);input.max=String(max);input.step='0.01'
    input.value=String(caseLimits(getLegacyConfig())[key==='case_threshold'?'threshold':'margin'])
    input.title=note
    input.onchange=()=>{
      const value=input.valueAsNumber
      if(Number.isFinite(value)&&value>=min&&value<=max){updateConfig({[key]:Math.round(value*100)/100});render()}
      else input.value=String(caseLimits(getLegacyConfig())[key==='case_threshold'?'threshold':'margin'])
    }
    const l=tag('label',caption);l.append(input);parts.lernen.append(l)
  }
  for(const [key,caption,fallback,part] of [
    ['suggestions','Ablagevorschläge auf Karten anzeigen',true,'darstellung'],['compact_cards','Kompakte Karten',true,'darstellung'],['show_ai_summary','KI-Zusammenfassung auf Karten',true,'darstellung'],
    ['reply_to_offen','Bei erkannter Antwort die wartende Karte automatisch bearbeiten',false,'board']
  ] as const){
    const input=document.createElement('input');input.type='checkbox'
    input.checked=(getLegacyConfig()[key]??fallback)===true
    input.onchange=()=>{updateConfig({[key]:input.checked});render();void correspondence.refresh()}
    const label=tag('label','');label.append(input,' '+caption);parts[part].append(label)
  }
  const vipButton=tag('button','VIP-Liste bearbeiten …');vipButton.type='button';vipButton.id='editVip';vipButton.onclick=()=>views.editVip();parts.board.append(vipButton)
  syncColors=colorSettings(parts.outlook,service,()=>isLive(),render)
  initDetailBar()
  dialog.onclose=()=>{suggestionVersion++;if(selected)readerTargets().get(selected.id)?.focus()}
  // Bei großen Postfächern kostet jedes Neuzeichnen spürbar; dort wartet die Suche kurz auf das Tippende.
  let searchTimer=0
  search.oninput=()=>{
    syncSaveView()
    clearTimeout(searchTimer)
    if(mails.length<1000)render()
    else searchTimer=window.setTimeout(render,180)
  }
  el('saveView').onclick=()=>{
    el('saveViewError').textContent=''
    el<HTMLInputElement>('saveViewName').value=''
    el<HTMLDialogElement>('saveViewDialog').showModal()
    el<HTMLInputElement>('saveViewName').focus()
  }
  el('saveViewCancel').onclick=()=>el<HTMLDialogElement>('saveViewDialog').close()
  el('saveViewOk').onclick=saveCurrentView
  el<HTMLDialogElement>('saveViewDialog').querySelector('form')!.onsubmit=event=>{event.preventDefault();saveCurrentView()}
  const quickEditor=mountQuickStepEditor(el('quickStepsBody'))
  refreshQuickEditor=()=>{if(el<HTMLDialogElement>('quickStepsDialog').open)quickEditor.refresh()}
  el('quickStepsOpen').onclick=()=>{
    el<HTMLDetailsElement>('moreTools').open=false
    quickEditor.refresh()
    el<HTMLDialogElement>('quickStepsDialog').showModal()
  }
  semantic=initSemanticSearch({mails:()=>mails,word:matchesQuery,render,input:search,toggle:el<HTMLButtonElement>('semanticToggle')})
  views.setRelevance(()=>semantic?.relevance())
  undoButton.onclick=()=>void undo()
  back.onclick=()=>{if(busy)return;connection=undefined;sourceUpdated(demoMails,'demo',demoFolders,'');notify('')}
  if(service) {
    inboxButton.hidden=false;inboxButton.onclick=()=>void connect()
    el('openOriginal').onclick=()=>{if(isLive()&&selected)void openOriginal(selected)}
    el('connectOutlook').onclick=()=>void connect(true)
    const outlookTest=el<HTMLButtonElement>('outlookTest')
    outlookTest.hidden=!!pythonBoard
    outlookTest.onclick=()=>void openOutlookTest()
    for(const button of document.querySelectorAll<HTMLButtonElement>('button[data-draft]'))
      button.onclick=()=>{if(selected)void draft(selected,button.dataset.draft!,el<HTMLSelectElement>('draftSnippet').value)}
    window.addEventListener('mailboard:foldersChanged',()=>void reloadFolders())
  }
  el('loadOlder').onclick=()=>void loadFolderHistory()
  let nextPoll=0,polling=false,dragging=false
  document.addEventListener('dragstart',()=>{dragging=true})
  for(const event of ['dragend','drop'])document.addEventListener(event,()=>{dragging=false},true)
  window.setInterval(async()=>{
    const unavailable=()=>!isLive() || busy || folderHistory.loading || dragging || document.hidden || !!document.querySelector('dialog[open]')
    if(polling || unavailable() || Date.now()<nextPoll)return
    const seconds=Number(getLegacyConfig().poll_seconds??30)
    if(seconds<=0)return
    nextPoll=Date.now()+Math.max(5,seconds)*1000
    const previous=mails,key=scope,items=folders,version=mutationVersion
    const stillCurrent=()=>!unavailable() && previous===mails && key===scope && items===folders && version===mutationVersion
    polling=true
    try{
      const {rows,source}=await readRows(key,items)
      // The user can keep navigating and working while COM reads. Prefer their new state.
      if(!stillCurrent())return
      if(source!==activeTransport){
        if(source==='server-demo'||activeTransport==='server-demo'){
          sourceUpdated(rows,'outlook',items,key,source)
          return
        }
        showSource('outlook',source)
      }
      hydrate(rows,items)
      // Das normale Lesefenster wandert mit neuen Mails weiter. Die geöffnete
      // Historie bleibt bis zum nächsten expliziten Ordnerabruf sichtbar.
      if(folderHistory.cursor!==undefined){
        for(const row of rows)folderHistory.snapshot.set(row.id,row)
        const fresh=new Set(rows.map(row=>row.id))
        mails=[...rows,...Array.from(folderHistory.snapshot.values()).filter(row=>!fresh.has(row.id))]
      }else mails=rows
      render();void queueAnalyses();void correspondence.refresh()
    }catch(error){
      if(stillCurrent()){
        const message=errorText(error)
        if(/Outlook ist geschlossen|Verbindung zu Outlook wurde unterbrochen/i.test(message))sourceUpdated([],'offline',[],'')
        notify(message)
      }
    }
    finally{polling=false}
  },5000)
  document.addEventListener('keydown',e=>{
    if(e.defaultPrevented||!(e.ctrlKey||e.metaKey))return
    if(e.key.toLowerCase()==='f'&&!document.querySelector('dialog[open]')){e.preventDefault();search.focus()}
    const undoBlocked=el<HTMLDialogElement>('moveConfirm').open || el<HTMLDialogElement>('saveViewDialog').open || el<HTMLDialogElement>('quickStepsDialog').open
    if(e.key.toLowerCase()==='z'&&!(e.target instanceof HTMLInputElement || e.target instanceof HTMLTextAreaElement) && !undoBlocked){e.preventDefault();void undo()}
  })
  sourceUpdated([],'offline',[],'')
  if(service)await connect()
  else if(pythonBoard==='demo'){sourceUpdated(demoMails,'demo',demoFolders,'');inboxButton.hidden=true}
  else notify('Für das Outlook-Postfach Mail-Board.cmd unter Windows öffnen.')
}
start().catch(e=>notify('Das Board konnte nicht starten: '+errorText(e)))
