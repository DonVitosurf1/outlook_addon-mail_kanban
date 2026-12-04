"""Kartenanzahl, einzelne Unterhaltungen und Lesereihenfolge im Browser."""
import os
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Thread

from playwright.sync_api import expect, sync_playwright


bridge = """
localStorage.setItem('board.layout.intro','1')
const rows=['Alt','Mitte','Neu','Einzeln'].map((subject,i)=>({
 id:'A'+i,folderId:'01',folder:'Posteingang',status:'Offen',subject,sender:'Person '+i,
 received:'2026-12-0'+(i+1)+'T10:00:00',conversationId:i<3?'T':'',tags:[],attachments:[],body:subject
}))
window.__TAURI__={core:{invoke:async cmd=>{
 if(cmd==='outlook_folders')return JSON.stringify([{id:'01',name:'Posteingang',path:'',isInbox:true}])
 if(cmd==='outlook_board')return JSON.stringify({source:'python',rows})
 if(cmd==='outlook_correspondence')return '{"sent":[],"incoming":[]}'
 return '[]'
}}}
"""

with ThreadingHTTPServer(('127.0.0.1', 0), partial(SimpleHTTPRequestHandler,
        directory=Path(__file__).resolve().parents[1]/'dist')) as server:
    Thread(target=server.serve_forever, daemon=True).start()
    try:
        with sync_playwright() as pw:
            browser=pw.chromium.launch(executable_path=os.environ.get('CHROMIUM'))
            page=browser.new_page()
            page.add_init_script(bridge)
            page.goto(f'http://127.0.0.1:{server.server_port}')
            expect(page.locator('#summary')).to_contain_text('4 Mails · 2 Karten · 2 in Unterhaltungen zusammengefasst')
            page.locator('.thread-card summary').click()
            members=page.locator('[data-thread-mail]')
            assert members.locator('span').all_text_contents()==['Alt','Mitte','Neu']
            expect(members.nth(1)).to_contain_text('Person 1')
            members.nth(0).click()
            expect(page.locator('#subject')).to_have_text('Alt')
            page.keyboard.press('ArrowRight')
            expect(page.locator('#subject')).to_have_text('Mitte')
            page.keyboard.press('Escape')
            expect(members.nth(1)).to_be_focused()
            page.locator('#showIndividual').click()
            expect(page.locator('.card')).to_have_count(4)
            page.locator('.card').first.click()
            expect(page.locator('#readerPrev')).to_be_disabled()
            expect(page.locator('#readerPosition')).to_have_text('1 von 4')
            page.locator('#readerNext').click()
            expect(page.locator('#subject')).to_have_text('Neu')
            page.keyboard.press('ArrowLeft')
            expect(page.locator('#subject')).to_have_text('Einzeln')
            page.keyboard.press('Escape')
            expect(page.locator('.card').first).to_be_focused()
            page.locator('#search').fill('Mitte')
            expect(page.locator('#summary')).to_contain_text('1 von 4 Mails · Suche „Mitte“')
            page.locator('.card').click()
            expect(page.locator('#readerPosition')).to_have_text('1 von 1')
            expect(page.locator('#readerNext')).to_be_disabled()
            browser.close()
    finally:
        server.shutdown()
