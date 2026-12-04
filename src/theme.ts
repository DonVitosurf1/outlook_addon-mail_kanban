/** Farbschema: folgt dem System oder ist fest Hell oder Dunkel. Die Farben selbst stehen als light-dark() in board.css. */
export type Theme = 'system' | 'light' | 'dark'

const key = 'mailboard-theme'
const labels: [Theme, string][] = [['system', 'Wie System'], ['light', 'Hell'], ['dark', 'Dunkel']]

export function loadTheme(): Theme {
  try {
    const value = localStorage.getItem(key)
    return value === 'light' || value === 'dark' ? value : 'system'
  } catch { return 'system' }
}

export function applyTheme(theme: Theme) {
  if (theme === 'system') delete document.documentElement.dataset.theme
  else document.documentElement.dataset.theme = theme
}

function save(theme: Theme) {
  try {
    if (theme === 'system') localStorage.removeItem(key)
    else localStorage.setItem(key, theme)
  } catch { /* optional */ }
}

// Früh anwenden, damit die Seite beim Start nicht kurz im falschen Schema erscheint.
applyTheme(loadTheme())

export function initTheme() {
  const select = document.getElementById('themeSelect') as HTMLSelectElement | null
  const set = (theme: Theme) => {
    applyTheme(theme)
    save(theme)
    if (select) select.value = theme
  }
  if (select) {
    select.value = loadTheme()
    select.onchange = () => set(select.value as Theme)
  }
  document.addEventListener('board-commands', event => {
    const entries = (event as CustomEvent<{ label: string; run: () => void }[]>).detail
    for (const [theme, label] of labels) {
      if (theme !== loadTheme()) entries.push({ label: 'Farbschema · ' + label, run: () => set(theme) })
    }
  })
}
