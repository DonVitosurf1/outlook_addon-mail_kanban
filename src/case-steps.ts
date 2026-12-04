/** Offene Vorgangsschritte im Lesebereich und das gemeinsame Formular für Erledigen und Schreiben. */
import {buildCaseItem, caseNames, caseProgress, type Case, type CaseItem} from './planning-logic'
import {newId, updateCase} from './planning-store'
import {localDay} from './views-logic'
import {element as make, button} from './dom'

const same=(a:string,b:string)=>a.localeCompare(b,'de',{sensitivity:'base'})===0
const draftHint=(live:boolean)=>live?'Öffnet eine neue Mail in Outlook.':'Entwürfe gibt es nur im Outlook-Postfach.'

/** Formular für einen neuen Punkt. `onAdd` liefert falsch, wenn der Punkt nicht gespeichert werden konnte. */
export function caseItemForm(onAdd:(item:CaseItem)=>boolean|void){
  const form=make('form');form.className='checklist-add'
  const kind=make('select');kind.setAttribute('aria-label','Art des Punkts')
  kind.add(new Option('Erledigen','do'));kind.add(new Option('Schreiben','write'))
  const text=make('input');text.maxLength=200;text.setAttribute('aria-label','Neuer Checklistenpunkt');text.placeholder='Neuer Punkt'
  const to=make('input');to.maxLength=320;to.setAttribute('aria-label','Empfänger');to.placeholder='An';to.hidden=true
  const subject=make('input');subject.maxLength=255;subject.setAttribute('aria-label','Betreff');subject.placeholder='Betreff';subject.hidden=true
  const due=make('input');due.type='date';due.setAttribute('aria-label','Termin für den neuen Punkt')
  const submit=make('button','Punkt hinzufügen');submit.type='submit'
  const error=make('p');error.setAttribute('role','alert')
  const sync=()=>{const write=kind.value==='write';text.hidden=write;to.hidden=subject.hidden=!write}
  kind.onchange=sync
  form.append(kind,text,to,subject,due,submit,error)
  form.onsubmit=event=>{
    event.preventDefault()
    error.textContent=''
    const item=buildCaseItem({id:newId(),kind:kind.value==='write'?'write':'do',text:text.value,to:to.value,subject:subject.value,due:due.value})
    if(!item){if(kind.value==='write')error.textContent='Bitte einen Betreff eingeben.';return}
    if(onAdd(item)===false)error.textContent='Der Punkt konnte nicht gespeichert werden.'
  }
  return form
}

type StepMail={id:string;tags:string[]}
type Options={
  cases():readonly Case[]
  canCompose():boolean
  compose(to:string,subject:string):Promise<void>
}

/** Zeigt die offenen Punkte der Vorgänge dieser Mail und legt neue Punkte an. */
export function renderCaseSteps(host:HTMLElement,mail:StepMail,options:Options){
  const open=caseNames(mail).flatMap(name=>{
    const found=options.cases().find(c=>same(c.name,name))
    return found&&!found.closed?[found]:[]
  })
  host.replaceChildren()
  host.hidden=!open.length
  if(!open.length)return
  let chosen=open[0].name
  const draw=(focus=false)=>{
    const current=options.cases().find(c=>same(c.name,chosen))??open.find(c=>same(c.name,chosen))??open[0]
    chosen=current.name
    const progress=caseProgress(current)
    const head=make('div');head.className='task-target'
    head.append(make('h3','Schritte'))
    if(open.length>1){
      const pick=make('select');pick.setAttribute('aria-label','Vorgang')
      for(const entry of open)pick.add(new Option(entry.name,entry.name))
      pick.value=current.name
      pick.onchange=()=>{chosen=pick.value;draw()}
      head.append(pick)
    }else head.append(make('span',current.name))
    const summary=make('p',progress.done+' von '+progress.total+' Punkten erledigt')
    const list=make('ul');list.className='checklist'
    const pending=current.items.filter(item=>!item.done)
    if(!pending.length)list.append(make('li','Keine offenen Punkte.'))
    for(const item of pending){
      const row=make('li')
      const done=make('input');done.type='checkbox';done.checked=false
      done.setAttribute('aria-label',item.text)
      done.onchange=()=>{updateCase(current.name,c=>{const entry=c.items.find(i=>i.id===item.id);if(entry)entry.done=true;return c},current);draw()}
      const label=make('label');label.append(done,' '+item.text)
      row.append(label)
      if(item.due)row.append(make('span',new Date(item.due+'T00:00:00').toLocaleDateString('de-DE')))
      if(item.kind==='write'){
        const live=options.canCompose()
        const draft=button('Entwurf öffnen',()=>{
          draft.disabled=true
          void options.compose(item.to||'',item.subject||item.text).finally(()=>{draft.disabled=!options.canCompose()})
        },'Entwurf öffnen: '+(item.subject||item.text))
        draft.disabled=!live
        draft.title=draftHint(live)
        const link=button('Mit dieser Mail abhaken',()=>{
          updateCase(current.name,c=>{const entry=c.items.find(i=>i.id===item.id);if(entry){entry.done=true;entry.mailId=mail.id};return c},current)
          draw()
        },'Mit dieser Mail abhaken: '+item.text)
        row.append(draft,link)
      }
      list.append(row)
    }
    const form=caseItemForm(item=>{
      const ok=updateCase(current.name,c=>({...c,items:[...c.items,item]}),{name:current.name,created:current.created||localDay(),items:[]})
      if(!ok)return false
      draw(true)
    })
    host.replaceChildren(head,summary,list,form)
    if(focus)host.querySelector<HTMLInputElement>('.checklist-add input:not([hidden])')?.focus()
  }
  draw()
}
