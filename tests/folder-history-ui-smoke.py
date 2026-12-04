"""Ordnerhistorie über die sichtbaren Steuerelemente mit einer simulierten Outlook-Brücke prüfen."""
import os
import shutil
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Thread

from playwright.sync_api import expect, sync_playwright

root = Path(__file__).resolve().parents[1]
server = ThreadingHTTPServer(("127.0.0.1", 0), partial(SimpleHTTPRequestHandler, directory=root / "dist"))
Thread(target=server.serve_forever, daemon=True).start()
bootstrap = """
localStorage.setItem('board.layout.intro','1')
localStorage.setItem('kanban-board-options-v1',JSON.stringify({poll_seconds:5,project_folders:['Alpha','Beta']}))
const folders=['Alpha','Beta'].map(id=>({id,name:id,path:id}))
const mail=(folder,i)=>({id:folder+i,folderId:folder,folder,status:'Offen',subject:folder+' '+i,sender:'Ada',
  received:new Date(Date.UTC(2026,11,1,10)-i*60000).toISOString(),tags:[],attachments:[],body:''})
let fail=true
window.__TAURI__={core:{invoke:async(cmd,args={})=>{
  if(cmd==='outlook_folders')return JSON.stringify(folders)
  if(cmd==='outlook_correspondence')return '{"sent":[],"incoming":[]}'
  if(cmd==='outlook_folder')return JSON.stringify([mail(args.folder,window.newArrival?54:0)])
  if(cmd==='outlook_folder_page'){
    if(fail){fail=false;throw Error('Lesefehler im Test')}
    if(window.holdPage)await new Promise(r=>window.releasePage=r)
    const start=Number(args.cursor||0),end=Math.min(start+args.limit,54)
    return JSON.stringify({cards:Array.from({length:end-start},(_,i)=>mail(args.folder,start+i)),next:end<54?String(end):null})
  }
  return '[]'
}}}
"""
try:
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=os.getenv("CHROMIUM") or shutil.which("chromium"))
        page = browser.new_page(viewport={"width": 1280, "height": 800})
        page.clock.install()
        page.add_init_script(bootstrap)
        page.goto(f"http://127.0.0.1:{server.server_port}/")
        page.locator('#folders button[title="Alpha"]').click()
        load = page.get_by_role("button", name="Ältere Mails laden", exact=True)
        expect(load).to_be_visible(timeout=3000)
        page.locator(".card").first.click(modifiers=["Control"])
        load.click()
        expect(page.locator("#message")).to_contain_text("Lesefehler")
        load.click()
        expect(page.locator(".card")).to_have_count(51)
        expect(page.locator('#mail-Alpha0')).to_have_attribute('aria-pressed', 'true')
        page.locator("#board").evaluate("(el)=>el.scrollTop=180")
        scroll = page.locator("#board").evaluate("(el)=>el.scrollTop")
        assert scroll > 0
        load.click()
        expect(page.locator(".card")).to_have_count(54)
        assert page.locator("#board").evaluate("(el)=>el.scrollTop") == scroll
        expect(page.get_by_text("Alle verfügbaren Mails geladen.", exact=True)).to_be_visible()
        page.evaluate("window.newArrival=true")
        page.clock.fast_forward(5100)
        expect(page.locator('#mail-Alpha54')).to_be_attached()
        expect(page.locator('.card')).to_have_count(55)
        page.evaluate("window.newArrival=false")
        page.locator('#folders button[title="Beta"]').click()
        page.evaluate("window.holdPage=true")
        load.click()
        page.wait_for_function("typeof window.releasePage==='function'")
        page.locator('#folders button[title="Alpha"]').click()
        expect(page.locator("#title")).to_contain_text("Alpha")
        page.evaluate("window.releasePage()")
        expect(page.locator(".card")).to_have_count(1)
        expect(page.locator(".card")).to_contain_text("Alpha 0")
        # Bei ältester Mail zuerst stehen neue Seiten oberhalb der gerade gelesenen Karte.
        page.evaluate("window.holdPage=false")
        page.locator("#viewMenu summary").click()
        page.get_by_role("combobox", name="Sortierung").select_option("oldest")
        page.locator("#viewMenu summary").click()
        load.click()
        expect(page.locator(".card")).to_have_count(51)
        board = page.locator("#board")
        board.evaluate("(el)=>el.scrollTop=180")
        anchor, offset = board.evaluate("""el=>{
          const top=el.getBoundingClientRect().top
          const card=Array.from(el.querySelectorAll('.card')).find(c=>c.getBoundingClientRect().top>top+50)
          return [card.id,card.getBoundingClientRect().top-top]
        }""")
        load.click()
        expect(page.locator(".card")).to_have_count(54)
        current_offset = page.locator("#"+anchor).evaluate(
            "card=>card.getBoundingClientRect().top-card.closest('#board').getBoundingClientRect().top")
        assert abs(current_offset-offset)<2, (anchor, offset, current_offset)
        page.locator('#folders button[title="Beta"]').click()
        page.evaluate("window.holdPage=true; window.releasePage=null")
        load.click()
        page.wait_for_function("typeof window.releasePage==='function'")
        page.get_by_role("tab", name="Kalender").click()
        week = page.get_by_role("button", name="Diese Woche")
        week.focus()
        page.evaluate("window.holdPage=false; window.releasePage()")
        expect(page.locator("#message")).to_contain_text("50 weitere Mails geladen")
        expect(week).to_be_focused()
        page.get_by_role("tab", name="Board").click()
        expect(page.locator(".card")).to_have_count(51)
        print("OK: Retry, 50 neue Karten, Auswahl, Leseposition, Ende und Ordnerwechsel.")
        browser.close()
finally:
    server.shutdown()
