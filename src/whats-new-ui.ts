import changelog from '../CHANGELOG.md'
import { releases, SEEN_KEY, whatsNew } from './whats-new'

function read(): string | null {
  try { return localStorage.getItem(SEEN_KEY) } catch { return null }
}
function markSeen() {
  try { localStorage.setItem(SEEN_KEY, __APP_VERSION__) } catch { /* Ohne Speicher erscheint der Hinweis beim nächsten Start erneut. */ }
}

function show(version: string, changes: string[]) {
  const dialog = document.getElementById('whatsNewDialog') as HTMLDialogElement
  dialog.querySelector('h2')!.textContent = 'Neu in ' + version
  dialog.querySelector('ul')!.replaceChildren(...changes.map(text => {
    const item = document.createElement('li')
    item.textContent = text
    return item
  }))
  if (!dialog.open) dialog.showModal()
}

/**
 * Zeigt nach einem Update einmal, was neu ist, und verbindet „Was ist neu“ im Werkzeuge-Menü.
 * Ohne gespeicherte Version (Erststart oder Update von 0.2.2) wird nur die laufende Version gemerkt.
 */
export function initWhatsNew() {
  const log = releases(changelog)
  document.getElementById('whatsNew')!.addEventListener('click', () => {
    const current = log.find(r => r.version === __APP_VERSION__)
    show(__APP_VERSION__, current?.changes.length ? current.changes : ['Für diese Version sind keine Änderungen eingetragen.'])
  })
  const seen = read()
  const news = whatsNew(__APP_VERSION__, seen, seen === null, log)
  if (news) show(news.version, news.changes)
  // Schon beim Anzeigen gemerkt: Das close-Ereignis kommt asynchron und ginge bei sofortigem Neuladen verloren.
  markSeen()
}
