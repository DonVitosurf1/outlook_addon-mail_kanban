"""Tastenkürzel über die sichtbare Oberfläche belegen, verwenden und zurücksetzen."""
import os
import shutil
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Thread

from playwright.sync_api import expect, sync_playwright


def check_shortcuts(page, base_url):
    page.goto(base_url)
    page.locator('#moreTools summary').click()
    page.locator('#backDemo').click()
    dialog = page.locator('#cockpit-dialog')
    # In einem Eingabefeld bleibt ? ein normales Zeichen.
    page.locator('#search').focus()
    page.keyboard.press('?')
    expect(dialog).to_be_hidden()
    page.locator('#search').fill('')
    page.locator('body').click(position={'x': 2, 'y': 2})
    page.keyboard.press('?')
    expect(dialog.get_by_role('heading', name='Tastenkürzel')).to_be_visible()
    for group in ['Karte', 'Board', 'Ansichten', 'Triage', 'Dialoge']:
        expect(dialog.get_by_role('table', name=group)).to_be_visible()
    expect(dialog.locator('kbd', has_text='Strg').first).to_be_visible()
    page.keyboard.press('Escape')
    expect(dialog).to_be_hidden()
    # Über die Hilfe erreichbar.
    page.keyboard.press('F1')
    dialog.get_by_role('button', name='Tastenkürzel anzeigen').click()
    expect(dialog.get_by_role('heading', name='Tastenkürzel')).to_be_visible()
    snooze = dialog.get_by_role('row').filter(has_text='Wiedervorlage setzen')
    preview = dialog.get_by_role('row').filter(has_text='Vorschau ein- oder ausblenden')
    snooze.get_by_role('button', name='Ändern', exact=True).click()
    page.keyboard.press('Control+k')
    expect(snooze).to_contain_text('Befehlspalette')
    page.keyboard.press('Shift+j')
    expect(snooze.locator('kbd').first).to_have_text('Umschalt')
    preview.get_by_role('button', name='Ändern', exact=True).click()
    page.keyboard.press('v')
    page.keyboard.press('Escape')
    expect(dialog).to_be_hidden()
    search = page.locator('#search')
    search.focus()
    page.keyboard.type('vJ')
    expect(search).to_have_value('vJ')
    search.fill('')
    card = page.locator('#mail-DEMO0000')
    card.focus()
    card.press('v')
    expect(page.get_by_role('complementary', name='Kurzvorschau')).to_be_visible()
    card.press('v')
    card.press('w')
    expect(page.locator('dialog[open]')).to_have_count(0)
    card.press('Shift+j')
    expect(page.get_by_role('dialog', name='Wiedervorlage')).to_be_visible()
    page.keyboard.press('Escape')
    card.press('Shift+F10')
    expect(page.get_by_role('menuitem', name='Wiedervorlage Umschalt+J')).to_be_visible()
    page.keyboard.press('Escape')
    card.press('Control+k')
    page.locator('#paletteFilter').fill('Wiedervorlage')
    expect(page.get_by_role('option', name='Wiedervorlage (Umschalt+J)')).to_be_visible()
    page.keyboard.press('Escape')
    card.click()
    detail = page.locator('#detail')
    detail.locator('#readerBoard > summary').click()
    expect(detail.locator('[data-act=snoozeUntil]')).to_have_attribute('aria-keyshortcuts', 'Shift+J')
    detail.press('Shift+j')
    expect(page.get_by_role('dialog', name='Wiedervorlage')).to_be_visible()
    page.keyboard.press('Escape')
    page.keyboard.press('Escape')
    page.reload()
    page.keyboard.press('?')
    expect(snooze).to_contain_text('Umschalt+J')
    snooze.get_by_role('button', name='Zurücksetzen', exact=True).click()
    expect(snooze.locator('kbd')).to_have_text('W')
    expect(preview.locator('kbd')).to_have_text('V')


if __name__ == '__main__':
    dist = Path(__file__).resolve().parents[1] / 'dist'
    with ThreadingHTTPServer(('127.0.0.1', 0), partial(SimpleHTTPRequestHandler, directory=dist)) as server:
        Thread(target=server.serve_forever, daemon=True).start()
        try:
            with sync_playwright() as pw:
                browser = pw.chromium.launch(executable_path=os.getenv('CHROMIUM') or shutil.which('chromium'))
                page = browser.new_page()
                page.add_init_script("localStorage.setItem('board.layout.intro','1')")
                errors = []
                page.on('pageerror', lambda error: errors.append(str(error)))
                check_shortcuts(page, f'http://127.0.0.1:{server.server_port}')
                assert not errors, errors
                browser.close()
                print('OK – Kürzel belegen, Konflikt anzeigen, Karte, Menü, Palette, Eingabefokus und Zurücksetzen')
        finally:
            server.shutdown()
