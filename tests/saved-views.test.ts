import {strict as assert} from 'node:assert'
import test from 'node:test'
import {rememberView, removeView} from '../src/saved-views'
import {loadSavedViews, saveSavedViews, useSamplePlanning} from '../src/planning-store'

function memoryStorage() {
  const store = new Map<string, string>()
  Object.defineProperty(globalThis, 'localStorage', {configurable: true, value: {
    getItem: (key: string) => store.get(key) ?? null,
    setItem: (key: string, value: string) => { store.set(key, value) },
  }})
}

test('Sicht merken prüft Name und Abfrage und hängt an', () => {
  const first = rememberView([], 'VIP diese Woche', 'von:chef seit:woche')
  assert.equal(first.ok, true)
  if (!first.ok) return
  assert.equal(first.views[0].query, 'von:chef seit:woche')
  assert.equal(rememberView(first.views, '  vip diese woche ', 'von:x').ok, false)
  assert.equal(rememberView(first.views, '', 'von:x').ok, false)
  assert.equal(rememberView(first.views, 'Leer', '   ').ok, false)
  assert.equal(rememberView([], 'Name', 'x'.repeat(201)).ok, false)
  assert.equal(removeView(first.views, first.views[0].id).length, 0)
})
test('Beispielpostfach behält Sichten für sich', () => {
  memoryStorage()
  useSamplePlanning(false)
  saveSavedViews([])
  useSamplePlanning(true)
  const saved = rememberView([], 'Nur Demo', 'status:warten')
  assert.equal(saved.ok, true)
  if (!saved.ok) return
  assert.equal(saveSavedViews(saved.views), true)
  assert.equal(loadSavedViews().length, 1)
  useSamplePlanning(false)
  assert.equal(loadSavedViews().length, 0)
  useSamplePlanning(false)
})
