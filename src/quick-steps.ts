import {addDays, isoWeekday} from './planning-logic'

export type Status = 'Offen' | 'In Bearbeitung' | 'Warten' | 'Erledigt'
export type StepAction =
  | {type: 'status'; value: Status}
  | {type: 'archive'}
  | {type: 'focus'; on: boolean}
  | {type: 'followUp'; workdays: number}
  | {type: 'snooze'; workdays: number}
  | {type: 'note'; text: string}
export type QuickStep = {id: string; name: string; actions: StepAction[]}
export type MailPatch = {
  status?: Status
  followUp?: string
  snoozeUntil?: string
  note?: string
  focus?: boolean
  archive?: boolean
}

const statuses = new Set<Status>(['Offen', 'In Bearbeitung', 'Warten', 'Erledigt'])

export function addWorkdays(day: string, workdays: number) {
  let left = Math.max(0, Math.min(30, Math.floor(Number.isFinite(workdays) ? workdays : 0)))
  let cursor = day
  while (left > 0) {
    cursor = addDays(cursor, 1)
    if (isoWeekday(cursor) <= 5) left--
  }
  return cursor
}

export function defaultQuickSteps(): QuickStep[] {
  return [
    {id: 'done-archive', name: 'Erledigt und archivieren', actions: [{type: 'status', value: 'Erledigt'}, {type: 'archive'}]},
    {id: 'wait-follow', name: 'Warten und in 3 Werktagen nachfassen', actions: [{type: 'status', value: 'Warten'}, {type: 'followUp', workdays: 3}]},
    {id: 'progress-snooze', name: 'In Bearbeitung und Wiedervorlage in 2 Werktagen', actions: [{type: 'status', value: 'In Bearbeitung'}, {type: 'snooze', workdays: 2}]},
  ]
}

export function compileQuickStep(step: QuickStep, today: string): MailPatch {
  const patch: MailPatch = {}
  let explicitStatus = false
  let followUp = false
  for (const action of step.actions) {
    if (action.type === 'status') { patch.status = action.value; explicitStatus = true }
    else if (action.type === 'archive') patch.archive = true
    else if (action.type === 'focus') patch.focus = action.on
    else if (action.type === 'followUp') { patch.followUp = addWorkdays(today, action.workdays); followUp = true }
    else if (action.type === 'snooze') patch.snoozeUntil = addWorkdays(today, action.workdays)
    else patch.note = action.text
  }
  if (followUp && !explicitStatus) patch.status = 'Warten'
  return patch
}

export function applyPatch<T extends {status: string; folder: string; tags: string[]; followUp?: string; snoozeUntil?: string; note?: string}>(
  mail: T, patch: MailPatch, options: {inInbox: boolean; archiveFolder?: string; focusTag: string},
): T {
  const next = {...mail, tags: [...mail.tags]}
  if (patch.status) next.status = patch.status
  if (patch.followUp !== undefined) next.followUp = patch.followUp
  if (patch.snoozeUntil !== undefined) next.snoozeUntil = patch.snoozeUntil
  if (patch.note !== undefined) next.note = patch.note
  const same = (tag: string) => tag.localeCompare(options.focusTag, 'de', {sensitivity: 'base'}) === 0
  if (patch.focus === true && !next.tags.some(same)) next.tags.push(options.focusTag)
  if (patch.focus === false) next.tags = next.tags.filter(tag => !same(tag))
  if (patch.archive && options.inInbox && options.archiveFolder) next.folder = options.archiveFolder
  return next
}

export function archiveSkipReason(patch: MailPatch, options: {inInbox: boolean; archiveFolder?: string}) {
  return patch.archive && options.inInbox && !options.archiveFolder ? 'Nicht archiviert, kein Archivziel.' : undefined
}

export function quickStepCommandLabel(name: string) {
  return 'Schnellschritt · ' + name
}

function workdays(value: unknown) {
  const days = typeof value === 'number' ? value : Number.NaN
  return Number.isInteger(days) ? Math.min(30, Math.max(1, days)) : undefined
}
function normalizeAction(raw: unknown): StepAction | undefined {
  if (!raw || typeof raw !== 'object') return undefined
  const row = raw as Record<string, unknown>
  if (row.type === 'status' && typeof row.value === 'string' && statuses.has(row.value as Status)) return {type: 'status', value: row.value as Status}
  if (row.type === 'archive') return {type: 'archive'}
  if (row.type === 'focus' && typeof row.on === 'boolean') return {type: 'focus', on: row.on}
  if (row.type === 'followUp') { const days = workdays(row.workdays); return days ? {type: 'followUp', workdays: days} : undefined }
  if (row.type === 'snooze') { const days = workdays(row.workdays); return days ? {type: 'snooze', workdays: days} : undefined }
  if (row.type === 'note' && typeof row.text === 'string' && row.text.trim()) return {type: 'note', text: row.text.trim().slice(0, 200)}
  return undefined
}
export function normalizeQuickSteps(raw: unknown): QuickStep[] {
  if (!Array.isArray(raw)) return []
  const steps: QuickStep[] = []
  for (const item of raw) {
    if (!item || typeof item !== 'object') continue
    const row = item as Record<string, unknown>
    if (typeof row.id !== 'string' || !row.id || typeof row.name !== 'string') continue
    const name = row.name.trim().slice(0, 60)
    const actions = (Array.isArray(row.actions) ? row.actions.flatMap(action => {
      const next = normalizeAction(action)
      return next ? [next] : []
    }) : []).slice(0, 6)
    if (!name || !actions.length) continue
    steps.push({id: row.id, name, actions})
    if (steps.length === 20) break
  }
  return steps
}

export function quickStepProblem(steps: readonly QuickStep[], draft: {name: string; actions: StepAction[]}, ignoreId?: string) {
  const name = draft.name.trim()
  if (!name) return 'Der Schritt braucht einen Namen.'
  if (name.length > 60) return 'Der Name ist zu lang.'
  if (!draft.actions.length) return 'Der Schritt braucht eine Aktion.'
  if (steps.some(step => step.id !== ignoreId && step.name.localeCompare(name, 'de', {sensitivity: 'base'}) === 0)) return 'Diesen Namen gibt es schon.'
  return undefined
}
