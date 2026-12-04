import assert from 'node:assert/strict'
import test from 'node:test'
import {ShortcutBindings,shortcutFor,shortcutGroups,shortcuts} from '../src/shortcuts'

test('Jede Gruppe ist belegt und Kürzel doppeln sich nicht innerhalb einer Gruppe',()=>{
  for(const group of shortcutGroups){
    const rows=shortcuts.filter(s=>s.group===group)
    assert.ok(rows.length>0,group)
    const keys=rows.map(s=>s.keys)
    assert.equal(new Set(keys).size,keys.length,group)
  }
  assert.ok(shortcuts.every(s=>shortcutGroups.includes(s.group)&&s.keys&&s.action))
})
test('shortcutFor liefert Kürzel für Aktionen',()=>{
  assert.equal(shortcutFor('reply'),'R')
  assert.equal(shortcutFor('reply-all'),'Umschalt+R')
  assert.equal(shortcutFor('accept-suggestion'),'Strg+Eingabe')
  assert.equal(shortcutFor('status-done'),'4')
})

test('Eine neue Belegung gilt für die Tastatur und lässt sich einzeln zurücksetzen',()=>{
  const bindings=new ShortcutBindings()
  assert.equal(bindings.assign('snooze','Umschalt+J'),undefined)
  assert.equal(bindings.assign('focus','Alt+B'),undefined)
  assert.equal(bindings.editableAction('W'),undefined)
  assert.equal(bindings.editableAction('Umschalt+J'),'snooze')
  assert.equal(bindings.assign('snooze'),undefined)
  assert.equal(bindings.editableAction('W'),'snooze')
  assert.equal(bindings.editableAction('Umschalt+J'),undefined)
  assert.equal(bindings.keys('focus'),'Alt+B')
})

test('Ein Konflikt benennt die wirksame Aktion und erhält beide Belegungen',()=>{
  const bindings=new ShortcutBindings()
  bindings.assign('focus','J')
  assert.match(bindings.assign('snooze','J')||'',/Fokus/)
  assert.match(bindings.assign('snooze','Strg+K')||'',/Befehlspalette/)
  assert.match(bindings.assign('snooze','Strg+7')||'',/Zielordner/)
  assert.match(bindings.assign('snooze','Umschalt+Pfeil links')||'',/Karten/)
  assert.match(bindings.assign('focus','Strg+Umschalt+F10')||'',/Kontextmenü/)
  assert.equal(bindings.keys('focus'),'J')
  assert.equal(bindings.keys('snooze'),'W')
})
