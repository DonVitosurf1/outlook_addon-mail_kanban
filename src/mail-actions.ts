import {actionRow, button, element} from './dom'
import type {Case, CaseItem} from './planning-logic'

export type Action = 'revise'|'compose'|'translate'|'findings'
export type Answer = {text:string}|{findings:{quote:string;reason:string}[]}
export type RunAction = (action:Action, source:string, instruction?:string)=>Promise<Answer>

function answerText(result:Answer){
  if(!('text' in result)||typeof result.text!=='string'||!result.text.trim())throw new Error('Das Modell hat keinen Text geliefert.')
  return result.text
}

export function revisionControls(editor:HTMLTextAreaElement,run:RunAction,busy:(value:boolean)=>void){
  const box=element('fieldset')
  const instruction=element('input')
  instruction.placeholder='Eigene Anweisung';instruction.setAttribute('aria-label','Eigene Anweisung')
  const status=element('p');status.setAttribute('role','status')
  let previous:string|undefined, version=0
  editor.oninput=()=>{version++}
  const undo=button('Vorherige Fassung',()=>{
    if(previous===undefined)return
    editor.value=previous;previous=undefined;undo.disabled=true;version++
    status.textContent='Vorherige Fassung wiederhergestellt.'
  })
  undo.disabled=true
  async function apply(order:string){
    const source=editor.value, start=version
    if(!source.trim()||!order.trim())return
    busy(true);box.disabled=true;status.textContent='Entwurf wird überarbeitet …'
    try{
      const text=answerText(await run('revise',source,order))
      if(!box.isConnected||editor.value!==source||version!==start){
        status.textContent='Der Entwurf wurde inzwischen geändert.';return
      }
      previous=source;editor.value=text;undo.disabled=false;status.textContent='Überarbeitung übernommen.'
    }catch(error){status.textContent=String(error)}
    finally{box.disabled=false;busy(false)}
  }
  box.append(element('legend','Entwurf überarbeiten'),actionRow(button('Kürzen',()=>void apply('Kürze den Text.')),
    button('Nur Rechtschreibung',()=>void apply('Korrigiere ausschließlich Rechtschreibung und Zeichensetzung.'))),
    actionRow(instruction,button('Anwenden',()=>void apply(instruction.value)),undo),status)
  return box
}

export function caseDraft(row:HTMLElement,entry:Case,item:CaseItem,run:RunAction,
    compose:(to:string,subject:string,text?:string)=>Promise<void>){
  const to=item.to||'',subject=item.subject||item.text
  const area=element('div'),status=element('p');status.setAttribute('role','status')
  const editor=element('textarea');editor.rows=5;editor.setAttribute('aria-label','Vorgangsentwurf')
  const open=button('Mit Text in Outlook öffnen',async()=>{
    if(!editor.value.trim())return
    open.disabled=true
    try{await compose(to,subject,editor.value)}catch(error){status.textContent=String(error)}
    finally{open.disabled=false}
  })
  const suggest=button('Text vorschlagen',async()=>{
    area.dataset.caseDraftOpen="true"
    suggest.disabled=true;status.textContent='Vorschlag wird erstellt …'
    try{
      const source=JSON.stringify({vorgang:entry.name,notiz:entry.note||'',empfänger:to,betreff:subject,frist:item.due||''})
      const text=answerText(await run('compose',source))
      if(!row.isConnected)return
      editor.value=text;area.append(editor,actionRow(open,button('Vorschau schließen',()=>{area.remove();caseDraft(row,entry,item,run,compose)})));suggest.hidden=true;status.textContent=''
    }catch(error){delete area.dataset.caseDraftOpen;status.textContent=String(error)}
    finally{suggest.disabled=false}
  })
  area.append(suggest,status);row.append(area)
}

export function readerActions(host:HTMLElement,body:HTMLElement,preview:string,full:()=>Promise<string>,
    active:()=>boolean,run:RunAction){
  const status=element('p'),translationScope=element('p'),results=element('div')
  status.setAttribute('role','status')
  let original=preview,translated=false,loaded=false
  async function perform(action:'translate'|'findings'){
    translate.disabled=true;check.disabled=true
    if(action==='findings')results.replaceChildren()
    status.textContent='Nachricht wird gelesen …'
    try{
      let part=false
      if(!loaded){
        try{
          const text=await full()
          if(text.trim()){original=text;loaded=true}else part=true
        }catch{part=true}
      }
      if(!active())return
      if(!original.trim())throw new Error('Kein lesbarer Nachrichtentext verfügbar.')
      const chars=Array.from(original)
      const source=chars.slice(0,12000).join('')
      const scope=part||chars.length>12000?'Ausschnitt · '+Array.from(source).length+' Zeichen. ':''
      status.textContent=scope+'Lokale KI arbeitet …'
      const result=await run(action,source)
      if(!active())return
      if(action==='translate'){
        body.textContent=answerText(result);translationScope.textContent=scope;translated=true;translate.textContent='Original anzeigen'
      }else{
        if(!('findings' in result)||!Array.isArray(result.findings))throw new Error('Ungültige Modellantwort.')
        const findings=result.findings.filter(f=>f.quote.trim()&&source.includes(f.quote)&&f.reason.trim())
        if(scope)results.append(element('p',scope))
        for(const f of findings)results.append(element('blockquote',f.quote),element('p',f.reason))
        if(!findings.length)results.append(element('p','Keine konkreten Hinweise im geprüften Text.'))
      }
      status.textContent=''
    }catch(error){if(active())status.textContent=String(error)}
    finally{translate.disabled=false;check.disabled=false}
  }
  const translate=button('Auf Deutsch lesen',()=>{
    if(translated){body.textContent=original;translationScope.textContent='';translated=false;translate.textContent='Auf Deutsch lesen';status.textContent=''}
    else void perform('translate')
  })
  const check=button('Auffälligkeiten zeigen',()=>void perform('findings'))
  host.replaceChildren(actionRow(translate,check),translationScope,status,results)
}
