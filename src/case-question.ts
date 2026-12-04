import {button,element} from './dom'
import type {ViewMail} from './views-logic'

export type CaseSource={id:string;subject:string;sender:string;received:string;text:string}
type Claim={text:string;evidence:{sourceId:string;quote:string}[]}

export function caseSources(mails:readonly ViewMail[],question:string):CaseSource[]{
  const ignored=new Set(['der','die','das','den','dem','des','ein','eine','einen','ist','sind','was','wie','wann','wer','wurde','und','für','von','mit'])
  const words=[...new Set(question.toLocaleLowerCase('de').match(/[\p{L}\p{N}]{3,}/gu)||[])]
    .filter(word=>!ignored.has(word)).sort((a,b)=>b.length-a.length)
  const ranked=mails.map(mail=>{
    const body=mail.body.toLocaleLowerCase('de'),subject=mail.subject.toLocaleLowerCase('de')
    const positions=words.map(word=>body.indexOf(word)).filter(pos=>pos>=0)
    const score=positions.length+words.filter(word=>subject.includes(word)).length
    const start=positions.length?Math.max(0,positions[0]-350):0
    return {mail,score,start}
  }).sort((a,b)=>b.score-a.score||(b.mail.received||'').localeCompare(a.mail.received||''))
  return ranked.slice(0,8).map(({mail,start})=>({
    id:mail.id,subject:mail.subject.slice(0,250),sender:mail.sender.slice(0,160),received:mail.received||'',
    text:[mail.subject.slice(0,250),mail.body.slice(start,start+1500)].filter(Boolean).join('\n')
  }))
}

const record=(v:unknown):v is Record<string,unknown>=>!!v&&typeof v==='object'
export function checkedClaims(answer:unknown,sources:CaseSource[]):Claim[]{
  if(!record(answer)||!Array.isArray(answer.claims))throw new Error('Das Modell lieferte eine ungültige Antwort.')
  const byId=new Map(sources.map(s=>[s.id,s]))
  const claims:Claim[]=[]
  for(const row of answer.claims){
    if(!record(row)||typeof row.text!=='string'||!row.text.trim()||!Array.isArray(row.evidence))continue
    const evidence:Claim['evidence']=[]
    for(const entry of row.evidence){
      if(!record(entry)||typeof entry.sourceId!=='string'||typeof entry.quote!=='string'||!entry.quote.trim())continue
      if(byId.get(entry.sourceId)?.text.includes(entry.quote))evidence.push({sourceId:entry.sourceId,quote:entry.quote})
    }
    if(evidence.length)claims.push({text:row.text,evidence})
  }
  return claims
}

export function caseQuestionForm(mails:()=>readonly ViewMail[],ask:(q:string,s:CaseSource[])=>Promise<unknown>,open:(id:string)=>void){
  const form=element('form'),label=element('label','Frage zum Vorgang'),field=element('input')
  field.required=true;field.maxLength=500;label.append(field)
  const submit=element('button','Vorgang fragen');submit.type='submit'
  const status=element('p'),result=element('div')
  status.setAttribute('role','status')
  form.append(label,submit,status,result)
  let version=0, validate:(()=>boolean)|undefined
  function sync(){
    if(!validate||validate())return
    version++;validate=undefined;result.replaceChildren()
    submit.disabled=false;field.readOnly=false
    status.textContent='Die Vorgangsmails haben sich geändert. Bitte erneut fragen.'
  }
  form.onsubmit=async event=>{
    event.preventDefault()
    const question=field.value.trim()
    if(!question||submit.disabled)return
    const linked=mails(),sources=caseSources(linked,question)
    const scope=sources.length+' von '+linked.length+' geladenen Vorgangsmails berücksichtigt.'
    result.replaceChildren()
    if(!sources.length){status.textContent='Keine geladenen Vorgangsmails vorhanden.';return}
    const request=++version, snapshot=JSON.stringify(sources)
    validate=()=>{
      const now=mails()
      return now.length===linked.length&&JSON.stringify(caseSources(now,question))===snapshot
    }
    submit.disabled=true;field.readOnly=true;status.textContent=scope+' Lokale KI arbeitet …'
    try{
      const answer=await ask(question,sources)
      sync()
      if(!form.isConnected||request!==version)return
      const currentIds=new Set(mails().map(m=>m.id))
      const claims=checkedClaims(answer,sources.filter(s=>currentIds.has(s.id)))
      status.textContent=scope+(claims.length?'':' Keine belegte Antwort gefunden.')
      for(const claim of claims){
        result.append(element('p',claim.text))
        for(const ref of claim.evidence){
          const source=sources.find(s=>s.id===ref.sourceId)!
          const link=button([source.subject||'(ohne Betreff)',source.sender,source.received.slice(0,10)].filter(Boolean).join(' · '),()=>{
            if(mails().some(m=>m.id===source.id))open(source.id)
            else status.textContent='Diese Mail gehört nicht mehr zum geladenen Vorgang.'
          })
          result.append(element('blockquote',ref.quote),link)
        }
      }
    }catch(error){if(form.isConnected&&request===version)status.textContent=String(error)}
    finally{if(request===version){submit.disabled=false;field.readOnly=false}}
  }
  return {node:form,sync}
}
