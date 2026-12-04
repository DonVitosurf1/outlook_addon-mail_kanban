/** Schmale Fenster: Die Seitenleiste öffnet sich als Schublade über dem Board. */
export function initNavToggle(){
  const toggle=document.getElementById('navToggle') as HTMLButtonElement|null
  const sidebar=document.querySelector<HTMLElement>('.sidebar')
  if(!toggle||!sidebar)return
  const set=(open:boolean)=>{
    if(open)document.body.dataset.navOpen='';else delete document.body.dataset.navOpen
    toggle.setAttribute('aria-expanded',String(open))
  }
  const isOpen=()=>'navOpen' in document.body.dataset
  toggle.onclick=()=>set(!isOpen())
  // Eine Auswahl in der Leiste schließt die Schublade, ebenso Escape und ein Klick neben die Leiste.
  sidebar.addEventListener('click',event=>{
    if((event.target as HTMLElement).closest('nav button, #cockpit-start'))set(false)
  })
  document.addEventListener('keydown',event=>{
    if(event.key==='Escape'&&isOpen()&&!document.querySelector('dialog[open]')){set(false);toggle.focus()}
  })
  document.addEventListener('click',event=>{
    if(isOpen()&&event.target===document.body)set(false)
  })
  window.matchMedia('(min-width: 48.01rem)').addEventListener('change',event=>{if(event.matches)set(false)})
}
