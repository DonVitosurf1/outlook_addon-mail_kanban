import {button, element} from './dom'
import {loadQuickSteps, saveQuickSteps} from './planning-store'
import {normalizeQuickSteps, quickStepProblem, type QuickStep, type Status, type StepAction} from './quick-steps'

const statuses: Status[] = ['Offen', 'In Bearbeitung', 'Warten', 'Erledigt']
const kinds: [string, string][] = [
  ['status', 'Status'],
  ['archive', 'Archivieren'],
  ['focus-on', 'Fokus an'],
  ['focus-off', 'Fokus aus'],
  ['followUp', 'Nachfassen in Werktagen'],
  ['snooze', 'Wiedervorlage in Werktagen'],
  ['note', 'Notiz'],
]

function kindOf(action: StepAction) {
  if (action.type === 'focus') return action.on ? 'focus-on' : 'focus-off'
  return action.type
}
function actionFrom(kind: string, value: string): StepAction {
  if (kind === 'status') return {type: 'status', value: (statuses.includes(value as Status) ? value : 'Offen') as Status}
  if (kind === 'focus-on') return {type: 'focus', on: true}
  if (kind === 'focus-off') return {type: 'focus', on: false}
  if (kind === 'followUp') return {type: 'followUp', workdays: clamp(value, 3)}
  if (kind === 'snooze') return {type: 'snooze', workdays: clamp(value, 2)}
  if (kind === 'note') return {type: 'note', text: value}
  return {type: 'archive'}
}
function clamp(value: string, fallback: number) {
  const days = Number.parseInt(value, 10)
  return Number.isInteger(days) ? Math.min(30, Math.max(1, days)) : fallback
}
function valueOf(action: StepAction) {
  if (action.type === 'status') return action.value
  if (action.type === 'followUp' || action.type === 'snooze') return String(action.workdays)
  if (action.type === 'note') return action.text
  return ''
}

export function mountQuickStepEditor(host: HTMLElement) {
  let steps = loadQuickSteps()
  let current = steps[0]?.id || ''
  let actions: StepAction[] = []
  const name = element('input')
  name.maxLength = 60
  name.setAttribute('aria-label', 'Name des Schnellschritts')
  const list = element('div')
  const status = element('p')
  const picker = element('select')
  picker.setAttribute('aria-label', 'Schnellschritt')
  picker.onchange = () => { current = picker.value; loadCurrent() }

  function loadCurrent() {
    const step = steps.find(item => item.id === current)
    name.value = step?.name || ''
    actions = step ? step.actions.map(action => ({...action})) : []
    drawActions()
  }
  function statusField(action: StepAction, index: number) {
    const select = element('select')
    select.setAttribute('aria-label', 'Status für Aktion ' + (index + 1))
    select.replaceChildren(...statuses.map(value => new Option(value, value)))
    select.value = action.type === 'status' ? action.value : 'Offen'
    select.onchange = () => { actions[index] = {type: 'status', value: select.value as Status} }
    return select
  }
  function drawActions() {
    list.replaceChildren(...actions.map((action, index) => {
      const row = element('div', '', 'quick-step-row')
      const kind = element('select')
      kind.setAttribute('aria-label', 'Aktion ' + (index + 1))
      kind.replaceChildren(...kinds.map(([value, label]) => new Option(label, value)))
      kind.value = kindOf(action)
      kind.onchange = () => {
        const seed = kind.value === 'followUp' ? '3' : kind.value === 'snooze' ? '2' : kind.value === 'status' ? 'Offen' : ''
        actions[index] = actionFrom(kind.value, seed)
        drawActions()
      }
      row.append(kind)
      if (kind.value === 'status') row.append(statusField(action, index))
      else if (kind.value === 'followUp' || kind.value === 'snooze' || kind.value === 'note') {
        const field = element('input')
        field.setAttribute('aria-label', 'Wert für Aktion ' + (index + 1))
        field.value = valueOf(action)
        field.maxLength = kind.value === 'note' ? 200 : 2
        field.inputMode = kind.value === 'note' ? 'text' : 'numeric'
        field.oninput = () => { actions[index] = actionFrom(kind.value, field.value) }
        row.append(field)
      }
      row.append(button('Entfernen', () => { actions.splice(index, 1); drawActions() }, 'Aktion ' + (index + 1) + ' entfernen'))
      return row
    }))
  }
  function draw() {
    picker.replaceChildren(...steps.map(step => new Option(step.name, step.id)), new Option('Neuer Schnellschritt', ''))
    picker.value = steps.some(step => step.id === current) ? current : ''
    current = picker.value
    loadCurrent()
  }
  const add = button('Aktion hinzufügen', () => {
    if (actions.length >= 6) { status.textContent = 'Höchstens 6 Aktionen.'; return }
    actions.push({type: 'archive'})
    status.textContent = ''
    drawActions()
  })
  const save = button('Speichern', () => {
    if (actions.some(action => action.type === 'note' && !action.text.trim())) {
      status.textContent = 'Die Notiz braucht einen Text.'
      return
    }
    const problem = quickStepProblem(steps, {name: name.value, actions}, current || undefined)
    if (problem) { status.textContent = problem; return }
    const id = current || 'step-' + Date.now().toString(36)
    const replacing = steps.some(step => step.id === id)
    if (!replacing && steps.length >= 20) { status.textContent = 'Höchstens 20 Schnellschritte.'; return }
    const draft: QuickStep = {id, name: name.value.trim(), actions}
    const next = replacing ? steps.map(step => step.id === id ? draft : step) : [...steps, draft]
    if (!saveQuickSteps(normalizeQuickSteps(next))) { status.textContent = 'Der Schritt konnte nicht gespeichert werden.'; return }
    steps = loadQuickSteps()
    if (!steps.some(step => step.id === id)) { status.textContent = 'Der Schritt konnte nicht gespeichert werden.'; return }
    current = id
    status.textContent = 'Schnellschritt gespeichert.'
    draw()
  })
  const remove = button('Löschen', () => {
    if (!current) { status.textContent = 'Der neue Schritt ist noch nicht gespeichert.'; return }
    if (!saveQuickSteps(steps.filter(step => step.id !== current))) { status.textContent = 'Der Schritt konnte nicht gelöscht werden.'; return }
    steps = loadQuickSteps()
    current = steps[0]?.id || ''
    status.textContent = 'Schnellschritt gelöscht.'
    draw()
  })
  const fresh = button('Neu', () => { current = ''; status.textContent = ''; draw() })
  const stepLabel = element('label', 'Schritt')
  stepLabel.append(picker)
  const nameLabel = element('label', 'Name')
  nameLabel.append(name)
  host.replaceChildren(stepLabel, nameLabel, list, add, fresh, save, remove, status)
  draw()
  return { refresh() { steps = loadQuickSteps(); status.textContent = ''; draw() } }
}
