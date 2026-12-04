/** Element mit Text. Eine Klasse wird nur gesetzt, wenn eine übergeben wird. */
export function element<K extends keyof HTMLElementTagNameMap>(tag:K, text='', className=''): HTMLElementTagNameMap[K] {
  const node=document.createElement(tag)
  node.textContent=text
  if(className) node.className=className
  return node
}

export function actionRow(...controls:HTMLElement[]) {
  const row=element('div','','action-row')
  row.append(...controls)
  return row
}

/** Nutzt denselben Verbindungsweg wie die Werkzeugleiste, auch aus einem Dialog. */
export function outlookConnectionEntry(beforeConnect?:()=>void){
  const connect=document.querySelector<HTMLButtonElement>('#connectOutlook:not([hidden])')
    ??document.querySelector<HTMLButtonElement>('#loadInbox:not([hidden])')
  if(!connect)return element('p','Öffne Mail-Board.cmd unter Windows, um dein Outlook-Postfach zu verbinden.')
  return button('Outlook verbinden',()=>{beforeConnect?.();connect.click()})
}

/** Knopf mit `type="button"`, damit er außerhalb eines Formulars nicht absendet. */
export function button(label:string, run:()=>void, aria=''): HTMLButtonElement {
  const node=element('button', label)
  node.type='button'
  node.onclick=run
  if(aria) node.setAttribute('aria-label', aria)
  return node
}
