import {addDays, weekStart} from './planning-logic'
import {localDay, matchesQuery, searchText, type ViewMail} from './views-logic'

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

type Token = { negate: boolean; key: string; value: string; phrase: boolean }
/** `-`? `schlüssel:`? "Wert in Anführungszeichen" oder ein Wort ohne Leerzeichen. */
const TOKEN = /(-?)(?:([\p{L}]+):)?"([^"]*)"|(\S+)/gu

/** Zerlegt die Suche. Ein offenes Anführungszeichen bleibt kein Teil der Wörter. */
function tokenize(query: string): Token[] {
  const tokens: Token[] = []
  for (const [, minus, quotedKey, quoted, plain] of query.matchAll(TOKEN)) {
    if (quoted !== undefined) {
      tokens.push({negate: minus === '-', key: quotedKey ? lower(quotedKey) : '', value: quoted.trim(), phrase: !quotedKey})
      continue
    }
    let raw = plain.replace(/"/g, '')
    const negate = raw.length > 1 && raw.startsWith('-')
    if (negate) raw = raw.slice(1)
    if (!raw) continue
    const colon = raw.indexOf(':')
    tokens.push({negate, key: colon > 0 ? lower(raw.slice(0, colon)) : '', value: colon > 0 ? raw.slice(colon + 1) : raw, phrase: false})
  }
  return tokens
}

/** Alter einer Mail in Kalendertagen bis `today`; NaN ohne lesbares Eingangsdatum. */
function ageInDays(mail: ViewMail, today: string) {
  const received = mail.received?.slice(0, 10) || ''
  if (!/^\d{4}-\d{2}-\d{2}$/.test(received)) return NaN
  return Math.round((Date.parse(today + 'T00:00:00Z') - Date.parse(received + 'T00:00:00Z')) / 86400000)
}

/** Prüfung für einen Operator, oder undefined, wenn das Wort kein (gültiger) Operator ist und frei gesucht wird. */
function operator(key: string, value: string, context: SearchContext): ((mail: ViewMail) => boolean) | undefined {
  if (key === 'hat') return lower(value) === 'anhang' ? mail => mail.attachments.length > 0 : undefined
  if (key === 'anhang') {
    const wanted = lower(value)
    return wanted === 'ja' || wanted === 'nein' ? mail => (mail.attachments.length > 0) === (wanted === 'ja') : undefined
  }
  if (key === 'älter' || key === 'aelter' || key === 'neuer') {
    if (!/^\d+$/.test(value)) return undefined
    const days = Number(value)
    return key === 'neuer' ? mail => ageInDays(mail, context.today) <= days : mail => ageInDays(mail, context.today) > days
  }
  if (!fieldKeys.has(key)) return undefined
  if (!value) return () => false
  switch (key) {
    case 'von': return mail => includes(mail.sender, value)
    case 'an': return mail => includes(mail.recipients, value)
    case 'betreff': return mail => includes(mail.subject, value)
    case 'ordner': return mail => includes(mail.folder, value) || includes(mail.folderPath, value)
    case 'kategorie': return mail => mail.tags.some(tag => same(tag, value))
    case 'status': return mail => same(mail.status, value)
    default: {
      const limit = dateBound(key as 'seit' | 'bis', value, context)
      return mail => {
        const received = mail.received?.slice(0, 10) || ''
        if (!limit || !/^\d{4}-\d{2}-\d{2}$/.test(received)) return false
        return key === 'seit' ? received >= limit : received <= limit
      }
    }
  }
}

/**
 * Suche mit Operatoren: von:, an:, betreff:, ordner:, kategorie:, status:, seit:/bis:, hat:anhang, anhang:ja|nein,
 * älter:N, neuer:N (Tage), "Phrase" und -wort. Ein Minus vor einem Operator schließt dessen Treffer aus.
 */
export function matchesSearch(mail: ViewMail, query: string, context: SearchContext) {
  const tokens = tokenize(query)
  const free: string[] = []
  const phrases: string[] = []
  const excluded: string[] = []
  for (let index = 0; index < tokens.length; index++) {
    const token = tokens[index]
    let value = token.value
    const next = tokens[index + 1]
    if (token.key === 'status' && !token.phrase && lower(value) === 'in' && next && !next.key && !next.negate && lower(next.value) === 'bearbeitung') {
      value = 'In Bearbeitung'
      index++
    }
    const check = token.key ? operator(token.key, value, context) : undefined
    if (check) {
      if (check(mail) === token.negate) return false
      continue
    }
    const text = lower(token.key ? token.key + ':' + value : value)
    if (!text) continue
    if (token.negate) excluded.push(text)
    else if (token.phrase) phrases.push(text)
    else free.push(text)
  }
  if (!phrases.length && !excluded.length) return matchesQuery(mail, free.join(' '))
  // Freie Wörter, Phrasen und Ausschlüsse prüfen denselben Text wie matchesQuery; er wird nur einmal gebaut.
  const hay = searchText(mail)
  return [...free, ...phrases].every(part => hay.includes(part)) && !excluded.some(part => hay.includes(part))
}
function words(text: string) {
  return text.trim().split(/\s+/).filter(Boolean)
}
/** True, wenn `token` (z. B. `hat:anhang`) als eigenes Wort im Suchtext steht, ohne Rücksicht auf Groß- und Kleinschreibung. */
export function hasOperator(text: string, token: string) {
  return words(text).some(word => same(word, token))
}
/** Hängt `token` an den Suchtext an oder entfernt jedes Vorkommen davon (Filter-Chips). */
export function toggleOperator(text: string, token: string) {
  const parts = words(text)
  return hasOperator(text, token) ? parts.filter(word => !same(word, token)).join(' ') : [...parts, token].join(' ')
}
