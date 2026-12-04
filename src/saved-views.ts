export type SavedView = { id: string; name: string; query: string }

const NAME_LIMIT = 40
const QUERY_LIMIT = 200
const LIST_LIMIT = 20

function freshId() {
  return Date.now().toString(36) + Math.random().toString(36).slice(2, 8)
}
function same(a: string, b: string) {
  return a.localeCompare(b, 'de', {sensitivity: 'base'}) === 0
}

export function normalizeSavedViews(raw: unknown): SavedView[] {
  if (!Array.isArray(raw)) return []
  const views: SavedView[] = []
  for (const item of raw) {
    if (!item || typeof item !== 'object') continue
    const row = item as Record<string, unknown>
    if (typeof row.id !== 'string' || !row.id || typeof row.name !== 'string' || typeof row.query !== 'string') continue
    const name = row.name.trim().slice(0, NAME_LIMIT)
    const query = row.query.trim().slice(0, QUERY_LIMIT)
    if (!name || !query) continue
    views.push({id: row.id, name, query})
    if (views.length === LIST_LIMIT) break
  }
  return views
}

export function rememberView(views: readonly SavedView[], name: string, query: string):
  {ok: true; views: SavedView[]} | {ok: false; reason: string} {
  const label = name.trim()
  const text = query.trim()
  if (!label) return {ok: false, reason: 'Die Sicht braucht einen Namen.'}
  if (label.length > NAME_LIMIT) return {ok: false, reason: 'Der Name ist zu lang.'}
  if (!text) return {ok: false, reason: 'Die Suche ist leer.'}
  if (text.length > QUERY_LIMIT) return {ok: false, reason: 'Die Suche ist zu lang.'}
  if (views.length >= LIST_LIMIT) return {ok: false, reason: 'Höchstens 20 Sichten.'}
  if (views.some(view => same(view.name, label))) return {ok: false, reason: 'Diesen Namen gibt es schon.'}
  return {ok: true, views: [...views, {id: freshId(), name: label, query: text}]}
}

export function removeView(views: readonly SavedView[], id: string) {
  return views.filter(view => view.id !== id)
}
