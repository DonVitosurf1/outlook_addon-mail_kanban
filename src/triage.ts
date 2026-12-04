/** Morgen-Triage direkt auf dem Board: Ein Banner führt durch drei Schritte, das Board zeigt nur die Karten des Schritts. */
import {focusReasonText, focusSuggestions} from './focus-suggest'
import {briefing, briefingText, inTriageStep, triageSteps, type Case, type Routine} from './planning-logic'
import {lastTriage, rememberTriage, skippedFocus} from './planning-store'
import type {ViewState} from './views'
import {showView} from './tabs'
import {localDay, type ViewMail} from './views-logic'
import {element as make, button} from './dom'

type Options = {
  getMails():readonly ViewMail[]
  isLive():boolean
  hasMailbox():boolean
  overdueDays():number
  views:{setExtraFilter(filter:((mail:ViewMail)=>boolean)|undefined):void; captureView():ViewState; restoreView(state:ViewState):void; reset():void}
  /** Bereitet das Board vor, etwa Ordnerauswahl im Demo-Postfach, und liefert die Rücknahme. */
  enter():()=>void
  render():void
  onPick(id:string):void
  routines():Routine[]
  markRoutine(id:string):void
  runRoutine(routine:Routine):void
  cases():Case[]
  toggleItem(caseName:string,itemId:string):void
  vips():readonly string[]
  adoptFocus(id:string):void
  dismissFocus(id:string):void
}

function stampText(stamp:number){return new Date(stamp).toLocaleString('de-DE',{weekday:'short',day:'2-digit',month:'2-digit',hour:'2-digit',minute:'2-digit'})}
function when(stamp:number|undefined){
  if(!stamp)return 'Neu in den letzten 24 Stunden'
  return 'Neu seit der letzten Triage ('+stampText(stamp)+')'
}

export function initTriage(options:Options){
  let active=false, step=0, briefingOpen=false
  let saved:ViewState|undefined, undoScope:(()=>void)|undefined
  const banner=make('section');banner.id='triage';banner.className='triage-banner';banner.hidden=true
  banner.setAttribute('aria-label','Morgen-Triage')
  document.getElementById('board')?.before(banner)
  const extra=make('section');extra.id='triageExtra';extra.hidden=true
  extra.setAttribute('aria-label','Briefing und Tagesfokus')
  document.getElementById('board')?.after(extra)
  // Der gelbe Hauptbutton im Kopf startet die Triage oder führt zu ihr zurück.
  const trigger=document.getElementById('triageStart') as HTMLButtonElement|null
  if(trigger)trigger.onclick=()=>start()
  function syncTrigger(){
    if(!trigger)return
    trigger.hidden=!options.hasMailbox()
    trigger.textContent=active?'Zur Triage':'Morgen-Triage starten'
    trigger.setAttribute('aria-pressed',String(active))
  }

  const predicate=()=>{
    const today=localDay(),overdue=options.overdueDays(),current=step
    return (mail:ViewMail)=>inTriageStep(mail,current,today,overdue)
  }
  function go(next:number){
    step=next;briefingOpen=false
    options.views.setExtraFilter(predicate())
    options.render()
    banner.querySelector<HTMLElement>('h2')?.focus()
  }
  function start(){
    showView('board')
    if(active){banner.querySelector<HTMLElement>('h2')?.focus();return}
    if(!options.hasMailbox()){
      const message=document.getElementById('message')
      if(message)message.textContent='Für die Morgen-Triage zuerst Outlook verbinden oder das Beispielpostfach öffnen.'
      return
    }
    saved=options.views.captureView()
    undoScope=options.enter()
    const search=document.getElementById('search') as HTMLInputElement|null
    if(search)search.value=''
    options.views.reset()
    active=true;banner.hidden=false
    go(0)
  }
  function stop(completed:boolean){
    if(!active)return
    if(completed)rememberTriage(options.isLive())
    active=false;banner.hidden=extra.hidden=true;banner.replaceChildren();extra.replaceChildren()
    document.getElementById('board')?.classList.remove('triage-empty')
    options.views.setExtraFilter(undefined)
    if(saved)options.views.restoreView(saved)
    undoScope?.();saved=undefined;undoScope=undefined
    options.render()
    document.getElementById('board')?.focus()
  }

  function renderBriefing(){
    const mails=options.getMails(),since=lastTriage(options.isLive())
    const b=briefing(mails,{overdueDays:options.overdueDays(),since,routines:options.routines(),cases:options.cases()})
    const details=make('details');details.className='triage-briefing';details.open=briefingOpen
    details.ontoggle=()=>{if(details.isConnected)briefingOpen=details.open}
    const body=make('div');body.className='triage-briefing-body'
    details.append(make('summary','Briefing'),body)
    const text=make('p',briefingText(b,{since:since?'seit '+stampText(since):undefined}));text.className='triage-briefing-text'
    body.append(text,make('p',[b.due.length+' heute dran',b.late.length+' Nachfassen fällig',b.undated.length+' Warten ohne Frist',
      b.reply.length+' Antwort nötig',...(b.fyi.length?[b.fyi.length+' zur Kenntnis']:[]),b.focus.length+' im Fokus',b.snoozed+' auf Wiedervorlage'].join(' · ')))
    const column=(title:string)=>{const box=make('div');box.className='triage-column';box.append(make('h3',title));body.append(box);return box}
    const fresh=column(when(since)+' · '+b.fresh.length)
    if(!b.fresh.length)fresh.append(make('p','Keine neuen Mails.'))
    const list=make('ul')
    for(const mail of b.fresh.slice(0,8)){
      const item=make('li');item.append(button([mail.subject||'(ohne Betreff)',mail.sender].join(' · '),()=>options.onPick(mail.id)));list.append(item)
    }
    if(b.fresh.length>8)list.append(make('li','und '+(b.fresh.length-8)+' weitere'))
    if(b.fresh.length)fresh.append(list)
    if(b.routines.length||b.checklist.length){
      const today=column('Heute anstehend')
      const tasks=make('ul')
      for(const {routine,since:day} of b.routines){
        const item=make('li');item.append(make('span',routine.title+(day<localDay()?' · seit '+new Date(day+'T00:00:00').toLocaleDateString('de-DE'):'')))
        if(routine.action)item.append(button('Öffnen',()=>options.runRoutine(routine)))
        item.append(button('Erledigt',()=>{options.markRoutine(routine.id);refresh()}))
        tasks.append(item)
      }
      for(const {case:name,item:entry} of b.checklist){
        const item=make('li');item.append(make('span',name+' · '+entry.text))
        item.append(button('Abhaken',()=>{options.toggleItem(name,entry.id);refresh()}))
        tasks.append(item)
      }
      today.append(tasks)
    }
    return details
  }

  function renderFocus(){
    if(step!==0)return
    const today=localDay()
    const mails=options.getMails()
    const picks=focusSuggestions(mails,{today,overdueDays:options.overdueDays(),vips:options.vips(),dismissed:skippedFocus(today)})
    if(!picks.length)return
    const byId=new Map(mails.map(mail=>[mail.id,mail]))
    const box=make('section');box.className='triage-focus';box.setAttribute('aria-label','Tagesfokus')
    box.append(make('h3','Fokus für heute'))
    const list=make('ul')
    for(const pick of picks){
      const mail=byId.get(pick.id)
      if(!mail)continue
      const item=make('li')
      const title=mail.subject||'(ohne Betreff)'
      item.append(
        button(mail.sender?title+' · '+mail.sender:title,()=>options.onPick(pick.id)),
        make('span',focusReasonText[pick.reason]),
        button('In den Fokus',()=>options.adoptFocus(pick.id)),
        button('Nicht vorschlagen',()=>options.dismissFocus(pick.id)),
      )
      list.append(item)
    }
    box.append(list)
    return box
  }

  function refresh(){
    syncTrigger()
    if(!active)return
    const focused=(banner.contains(document.activeElement)||extra.contains(document.activeElement))?(document.activeElement as HTMLElement).textContent:''
    const info=triageSteps[step]
    const count=options.getMails().filter(predicate()).length
    const head=make('div');head.className='triage-head'
    const title=make('h2',info.title);title.tabIndex=-1
    document.getElementById('board')?.classList.toggle('triage-empty',count===0)
    const counter=make('p',count===0?'Nichts zu tun in diesem Schritt':count===1?'1 Karte in diesem Schritt':count+' Karten in diesem Schritt');counter.setAttribute('aria-live','polite')
    head.append(make('p','Morgen-Triage · Schritt '+(step+1)+' von '+triageSteps.length),title,counter)
    const actions=make('div');actions.className='triage-actions'
    if(step>0)actions.append(button('Vorheriger Schritt',()=>go(step-1)))
    const next=step===triageSteps.length-1?button('Triage beenden',()=>stop(true)):button('Nächster Schritt',()=>go(step+1))
    next.className='primary'
    actions.append(next,button('Triage abbrechen',()=>stop(false)))
    const focus=renderFocus()
    banner.replaceChildren(head,make('p',info.hint),actions)
    extra.hidden=false;extra.replaceChildren(renderBriefing(),...(focus?[focus]:[]))
    if(focused)Array.from(document.querySelectorAll<HTMLElement>('#triage button,#triageExtra :is(button,summary)')).find(n=>n.textContent===focused)?.focus()
  }

  // Beim Wechsel zwischen Outlook, Beispielpostfach und Offline beginnt die Triage neu.
  document.addEventListener('mailboard:source-changed',()=>stop(false))
  document.addEventListener('keydown',event=>{
    if(event.defaultPrevented||!(event.ctrlKey||event.metaKey)||event.altKey||event.key.toLowerCase()!=='t'||document.querySelector('dialog[open]'))return
    event.preventDefault();start()
  })
  document.addEventListener('board-commands',event=>{
    const entries=(event as CustomEvent<{label:string;run:()=>void}[]>).detail
    if(!options.hasMailbox())return
    if(!active)entries.push({label:'Morgen-Triage starten (Strg+T)',run:start})
    else entries.push({label:'Morgen-Triage: nächster Schritt',run:()=>step<triageSteps.length-1?go(step+1):stop(true)},
      {label:'Morgen-Triage abbrechen',run:()=>stop(false)})
  })
  return {start,refresh,get active(){return active},finish:()=>stop(true),cancel:()=>stop(false)}
}
