import { hasOperator, toggleOperator } from './search-query'

/** Chips unter dem Suchfeld: sie schreiben nur Operatoren ins Feld, das Feld bleibt die einzige Quelle der Suche. */
const CHIPS: [label: string, token: string][] = [
  ['Mit Anhang', 'hat:anhang'],
  ['Älter als 30 Tage', 'älter:30'],
  ['Letzte 7 Tage', 'neuer:7'],
  ['Nur Warten', 'status:Warten'],
]

/**
 * Baut die Chips einmalig und liefert eine Funktion, die Sichtbarkeit und Zustand an das Suchfeld angleicht.
 * `operatorsActive` ist false, solange die Bedeutungssuche läuft: Dann gelten keine Operatoren und die Chips sind ausgeblendet.
 */
export function initSearchChips(search: HTMLInputElement, box: HTMLElement, operatorsActive: () => boolean = () => true): () => void {
  const buttons = CHIPS.map(([label, token]) => {
    const button = document.createElement('button')
    button.type = 'button'
    button.textContent = label
    button.title = 'Fügt „' + token + '“ in die Suche ein'
    button.onclick = () => {
      search.value = toggleOperator(search.value, token)
      search.dispatchEvent(new Event('input', { bubbles: true }))
      search.focus()
    }
    box.append(button)
    return { button, token }
  })
  const sync = () => {
    box.hidden = !search.value.trim() || !operatorsActive()
    for (const { button, token } of buttons) button.setAttribute('aria-pressed', String(hasOperator(search.value, token)))
  }
  search.addEventListener('input', sync)
  sync()
  return sync
}
