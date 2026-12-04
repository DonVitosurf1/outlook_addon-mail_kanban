"""Ordner anheften, per Tastatur öffnen und je Postfach wiederfinden."""
import os
import re
import shutil
from contextlib import ExitStack
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Thread

from playwright.sync_api import expect, sync_playwright


LIVE = """
localStorage.setItem('board.layout.intro','1')
const root = new URLSearchParams(location.search).get('mailbox')
const folders = [
  {id:'inbox',name:'Posteingang',path:'',isInbox:true},
  {id:'labor-nord',name:'Labor',path:'Nord/Labor'},
  {id:'labor-sued',name:'Labor',path:'Süd/Labor'},
].map(folder=>({...folder,rootId:root,parentId:root}))
window.__TAURI__ = {core:{invoke:async(op,args={})=>{
  if(op==='outlook_folders') return JSON.stringify(folders)
  if(op==='outlook_folder') {
    const folder=folders.find(f=>f.id===args.folder)
    const rows=[{id:'mail-'+folder.id,folderId:folder.id,folder:folder.name,
      sender:'Labor',subject:'Nachricht aus '+folder.path,body:'Probe',
      status:'Offen',tags:[],attachments:[],received:'2026-12-01T10:00:00'}]
    return JSON.stringify(rows)
  }
  if(op==='outlook_correspondence') return '{"incoming":[],"sent":[]}'
  if(op==='outlook_board'||op==='outlook_categories') return '[]'
  throw Error('Unerwarteter Befehl '+op)
}}}
"""

root = Path(__file__).resolve().parents[1]
with ThreadingHTTPServer(("127.0.0.1", 0), partial(SimpleHTTPRequestHandler, directory=root/"dist")) as server:
    Thread(target=server.serve_forever, daemon=True).start()
    with ExitStack() as stack:
        stack.callback(server.shutdown)
        pw = stack.enter_context(sync_playwright())
        browser = pw.chromium.launch(executable_path=os.getenv("CHROMIUM") or shutil.which("chromium"))
        context = browser.new_context(viewport={"width": 1440, "height": 900})
        context.add_init_script(LIVE)
        page = context.new_page()
        url = f"http://127.0.0.1:{server.server_port}/?mailbox="
        page.goto(url + "eins")
        nav = page.get_by_role("navigation", name="Ordner", exact=True)
        south = nav.get_by_title("Süd/Labor anheften", exact=True)
        release = nav.get_by_title("Anheftung lösen für Süd/Labor", exact=True)
        folder_names = nav.get_by_role("button", name=re.compile(r"^(Posteingang|Nord|Süd)"))
        expect(folder_names.first).to_contain_text("Posteingang")
        expect(south).to_be_visible()
        second = context.new_page()
        second.goto(url + "eins")
        north = second.get_by_title("Nord/Labor anheften", exact=True)
        expect(north).to_be_visible()
        south.focus()
        south.press("Space")
        expect(release).to_be_focused()
        expect(folder_names.first).to_contain_text("Süd/Labor")
        expect(nav.get_by_title("Nord/Labor anheften", exact=True)).to_be_visible()
        page.keyboard.press("Control+k")
        page.locator("#paletteFilter").fill("Ordner öffnen")
        open_commands = page.locator("#paletteList").get_by_role("option").all_text_contents()
        page.keyboard.press("Escape")
        nav.get_by_title("Nord/Labor", exact=True).click()
        page.locator("#mail-mail-labor-nord").press("Control+1")
        expect(page.locator("#moveConfirm")).to_be_visible()
        target = page.locator("#moveQuestion").inner_text()
        expect(page.locator("#moveConfirmOk")).to_have_text("Erlauben und verschieben")
        page.locator('#moveConfirm button[value="cancel"]').click()
        assert "nach „Süd/Labor“" in target, target
        assert open_commands == [
            "Ordner öffnen · Alle Mails", "Ordner öffnen · Süd/Labor",
            "Ordner öffnen · Posteingang", "Ordner öffnen · Nord/Labor",
        ], open_commands
        folder_names.first.click()
        expect(page.get_by_text("Nachricht aus Süd/Labor", exact=True).first).to_be_visible()
        # Die Anheftung im zweiten Fenster muss die erste erhalten.
        north.click()
        second.close()
        page.reload()
        expect(release).to_be_visible()
        nav.get_by_title("Anheftung lösen für Nord/Labor", exact=True).click()
        expect(folder_names.first).to_contain_text("Süd/Labor")
        page.goto(url + "zwei")
        expect(south).to_be_visible()
        expect(folder_names.first).to_contain_text("Posteingang")
        page.goto(url + "eins")
        release.click()
        expect(folder_names.first).to_contain_text("Posteingang")
        page.reload()
        expect(south).to_be_visible()
        expect(folder_names.first).to_contain_text("Posteingang")
        browser.close()
print("OK – Ordner-Pins nach Kennung, Tastaturbedienung, Reihenfolge und Postfachwechsel.")
