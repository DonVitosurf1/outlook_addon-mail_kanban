import {addDays, weekStart} from './planning-logic'
import {localDay, matchesQuery, type ViewMail} from './views-logic'

export type SearchContext = { today: string; triageAt?: number }

const fieldKeys = new Set(['von', 'an', 'betreff', 'ordner', 'kategorie', 'status', 'seit', 'bis'])

export function boardFilterUsesOperators(semanticActive: boolean) {
  return !semanticActive
}

function lower(value: string) {
  return value.toLocaleLowerCase('de')
}
function includes(hay: string | undefined, needle: string) {
  return lower(hay || '').includes(lower(needle))
}
function same(a: string, b: string) {
  return a.localeCompare(b, 'de', {sensitivity: 'base'}) === 0
}
function dateBound(kind: 'seit' | 'bis', value: string, context: SearchContext) {
  const token = lower(value)
  if (token === 'heute') return context.today
  if (kind === 'seit' && token === 'woche') return weekStart(context.today)
  if (kind === 'seit' && token === 'triage') {
    return context.triageAt !== undefined && Number.isFinite(context.triageAt)
      ? localDay(new Date(context.triageAt))
      : addDays(context.today, -1)
  }
  return /^\d{4}-\d{2}-\d{2}$/.test(value) ? value : undefined
}

export function matchesSearch(mail: ViewMail, query: string, context: SearchContext) {
  const free: string[] = []
  const tokens = query.trim().split(/\s+/).filter(Boolean)
  for (let index = 0; index < tokens.length; index++) {
    const token = tokens[index]
    if (lower(token) === 'hat:anhang') {
      if (!mail.attachments.length) return false
      continue
    }
    const colon = token.indexOf(':')
    const key = colon > 0 ? lower(token.slice(0, colon)) : ''
    if (!fieldKeys.has(key)) {
      free.push(token)
      continue
    }
    let value = token.slice(colon + 1)
    if (key === 'status' && lower(value) === 'in' && lower(tokens[index + 1] || '') === 'bearbeitung') {
      value = 'In Bearbeitung'
      index++
    }
    if (!value) return false
    if (key === 'von' && !includes(mail.sender, value)) return false
    if (key === 'an' && !includes(mail.recipients, value)) return false
    if (key === 'betreff' && !includes(mail.subject, value)) return false
    if (key === 'ordner' && !(includes(mail.folder, value) || includes(mail.folderPath, value))) return false
    if (key === 'kategorie' && !mail.tags.some(tag => same(tag, value))) return false
    if (key === 'status' && !same(mail.status, value)) return false
    if (key === 'seit' || key === 'bis') {
      const limit = dateBound(key, value, context)
      const received = mail.received?.slice(0, 10) || ''
      if (!limit || !/^\d{4}-\d{2}-\d{2}$/.test(received)) return false
      if (key === 'seit' && received < limit) return false
      if (key === 'bis' && received > limit) return false
    }
  }
  return matchesQuery(mail, free.join(' '))
}
