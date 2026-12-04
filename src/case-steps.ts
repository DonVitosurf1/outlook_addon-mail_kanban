/** Offene Vorgangsschritte im Lesebereich und das gemeinsame Formular für Erledigen und Schreiben. */
import {caseDraft,type RunAction} from './mail-actions'
import {buildCaseItem, caseNames, caseProgress, type Case, type CaseItem} from './planning-logic'
import {newId, updateCase} from './planning-store'
import {localDay} from './views-logic'
import {element as make, button} from './dom'

const same=(a:string,b:string)=>a.localeCompare(b,'de',{sensitivity:'base'})===0
const draftHint=(live:boolean)=>live?'Öffnet eine neue Mail in Outlook.':'Entwürfe gibt es nur im Outlook-Postfach.'

function labeled(caption:string,field:HTMLInputElement){
  const label=make('label');label.append(caption,field);return label
}
/** Formular für einen neuen Punkt. `onAdd` liefert falsch, wenn der Punkt nicht gespeichert werden konnte. */
export function caseItemForm(onAdd:(item:CaseItem)=>boolean|void){
  const form=make('form');form.className='case-step-form'
  const kind=make('div');kind.className='case-step-kind';kind.setAttribute('role','radiogroup');kind.setAttribute('aria-label','Art des Punkts')
  const choice=(value:string,caption:string,on:boolean)=>{
    const input=make('input');input.type='radio';input.name='case-step-kind';input.value=value;input.checked=on
    const label=make('label');label.append(input,' '+caption)
    input.onchange=sync
    return label
  }
  const text=make('input');text.maxLength=200;text.setAttribute('aria-label','Neuer Checklistenpunkt');text.placeholder='z. B. Angebot prüfen'
  const to=make('input');to.maxLength=320;to.setAttribute('aria-label','Empfänger');to.placeholder='z. B. labor@example.test'
  const subject=make('input');subject.maxLength=255;subject.setAttribute('aria-label','Betreff');subject.placeholder='z. B. Bestellung Filterspitzen'
  const task=labeled('Was ist zu tun?',text)
  const recipient=labeled('An wen?',to);recipient.hidden=true
  const about=labeled('Betreff',subject);about.hidden=true
  const due=make('input');due.type='date';due.setAttribute('aria-label','Termin für den neuen Punkt')
  const when=labeled('Termin, optional',due)
  const submit=make('button','Punkt hinzufügen');submit.type='submit'
  const hint=make('p','Etwas, das du noch tun musst.');hint.className='case-step-hint'
  const error=make('p');error.setAttribute('role','alert')
  function sync(){
    const write=kind.querySelector<HTMLInputElement>('input:checked')?.value==='write'
    task.hidden=!!write
    recipient.hidden=about.hidden=!write
    hint.textContent=write?'Eine Mail, die du noch schreiben musst.':'Etwas, das du noch tun musst.'
  }
  kind.append(choice('do','Sache erledigen',true),choice('write','Mail schreiben',false))
  form.append(hint,kind,task,recipient,about,when,submit,error)
  form.onsubmit=event=>{
    event.preventDefault()
    error.textContent=''
    const item=buildCaseItem({id:newId(),kind:kind.querySelector<HTMLInputElement>('input:checked')?.value==='write'?'write':'do',text:text.value,to:to.value,subject:subject.value,due:due.value})
    if(!item){if(kind.querySelector<HTMLInputElement>('input:checked')?.value==='write')error.textContent='Bitte einen Betreff eingeben.';return}
    if(onAdd(item)===false)error.textContent='Der Punkt konnte nicht gespeichert werden.'
  }
  return form
}

type StepMail={id:string;tags:string[]}
type Options={
  cases():readonly Case[]
  canCompose():boolean
  mailAction?():RunAction|undefined
  compose(to:string,subject:string,text?:string):Promise<void>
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
    const head=make('div');head.className='case-steps-head'
    const titles=make('div')
    titles.append(make('h3','Was noch zu tun ist'))
    const who=make('p')
    who.append('Vorgang ')
    if(open.length>1){
      const pick=make('select');pick.setAttribute('aria-label','Vorgang')
      for(const entry of open)pick.add(new Option(entry.name,entry.name))
      pick.value=current.name
      pick.onchange=()=>{chosen=pick.value;draw()}
      who.append(pick)
    }else who.append(make('strong',current.name))
    titles.append(who)
    head.append(titles)
    if(progress.total){const count=make('span',progress.done+' von '+progress.total+' erledigt');count.className='case-step-count';head.append(count)}
    const list=make('ul');list.className='checklist'
    const pending=current.items.filter(item=>!item.done)
    const next=pending[0]
    if(next)titles.append(make('p','Als Nächstes: '+next.text+(next.due?' · fällig am '+new Date(next.due+'T00:00:00').toLocaleDateString('de-DE'):'')))
    if(!pending.length&&progress.total)list.append(make('li','Alles erledigt.'))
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
        const run=options.mailAction?.()
        if(live&&run&&!item.done)caseDraft(row,current,item,run,options.compose)
      }
      list.append(row)
    }
    const form=caseItemForm(item=>{
      const ok=updateCase(current.name,c=>({...c,items:[...c.items,item]}),{name:current.name,created:current.created||localDay(),items:[]})
      if(!ok)return false
      draw(true)
    })
    host.replaceChildren(head,...(pending.length||progress.total?[list]:[]),form)
    if(focus)host.querySelector<HTMLInputElement>('.case-step-form [aria-label="Neuer Checklistenpunkt"]')?.focus()
  }
  draw()
}
