/**
 * Gesprächsstatus einer Mail: antworten, warten (Gegenseite), kenntnis, erledigt, automatisch.
 * Automatische Post (noreply, Kalender, Abwesenheit) ist nie „Antwort nötig“, auch wenn das Modell das sagt.
 * Fehlt der Status in einer älteren Analyse, bleibt nur das bisherige „Antwort nötig“.
 */

export const CONVERSATIONS = ['antworten', 'warten', 'kenntnis', 'erledigt', 'automatisch'] as const
export type Conversation = typeof CONVERSATIONS[number]

/** Neueste offene Mails mit Antwortbedarf, aus denen der Hintergrund einen Entwurf vorbereitet. */
export const DRAFT_AHEAD_POOL = 8
/** Höchstens so viele Entwürfe je Durchlauf, damit das Entwurfsmodell nicht leerläuft. */
export const DRAFT_AHEAD_BATCH = 3

const MACHINE = ['noreply', 'no-reply', 'donotreply', 'do-not-reply', 'mailer-daemon', 'postmaster', 'bounce', 'bounces', 'notification', 'notifications', 'newsletter']
const SUBJECTS = ['automatische antwort', 'automatic reply', 'auto-reply', 'out of office', 'abwesenheits', 'einladung:', 'invitation:', 'angenommen:', 'abgelehnt:', 'accepted:', 'declined:', 'tentative:', 'vorläufig:', 'abgesagt:', 'canceled:', 'cancelled:', 'zugestellt:', 'unzustellbar', 'undeliverable']

export function isConversation(value: unknown): value is Conversation {
  return typeof value === 'string' && (CONVERSATIONS as readonly string[]).includes(value)
}

/** Lokaler Teil der Absenderadresse, leer wenn keine Adresse erkennbar ist. */
export function senderLocal(sender: string) {
  const match = sender.match(/[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}/i)
  return (match?.[0].split('@')[0] || '').toLowerCase()
}

function machineLocal(local: string) {
  return local.split(/[._+]/).some(piece => MACHINE.some(part => piece === part || piece.startsWith(part + '-') || piece.endsWith('-' + part)))
}

/** Newsletter, Benachrichtigung, Abwesenheit oder Kalendereinladung, ohne das Modell zu fragen. */
export function isAutomatedMail(mail: {sender?: string; subject?: string; attachments?: readonly string[]}) {
  if (machineLocal(senderLocal(mail.sender || ''))) return true
  const subject = (mail.subject || '').trim().toLowerCase()
  if (SUBJECTS.some(prefix => subject.startsWith(prefix))) return true
  return (mail.attachments || []).some(name => name.trim().toLowerCase().endsWith('.ics'))
}

/**
 * Verbindlicher Gesprächsstatus. Leerer String: ältere Analyse ohne das Feld und ohne Antwortbedarf.
 * `antworten` setzt „Antwort nötig“, jeder andere Status nimmt es weg.
 */
export function settleConversation(mail: {sender?: string; subject?: string; attachments?: readonly string[]}, result: {antwort_noetig?: boolean; gespraech?: string}): Conversation | '' {
  if (isAutomatedMail(mail)) return 'automatisch'
  if (isConversation(result.gespraech)) return result.gespraech
  return result.antwort_noetig ? 'antworten' : ''
}

export function conversationLabel(kind: Conversation | '') {
  switch (kind) {
    case 'antworten': return 'Antwort nötig'
    case 'warten': return 'Gegenseite schuldet die Antwort'
    case 'kenntnis': return 'Zur Kenntnis'
    case 'erledigt': return 'Gespräch erledigt'
    case 'automatisch': return 'Automatische Post'
    default: return 'Kein Antwortbedarf erkannt'
  }
}

type AheadMail = {status?: string; isSent?: boolean; needsReply?: boolean; conversation?: string; received?: string}

/** Bis zu `DRAFT_AHEAD_BATCH` noch nicht vorbereitete Mails aus den `DRAFT_AHEAD_POOL` neuesten mit Antwortbedarf. */
export function draftAheadCandidates<T extends AheadMail>(mails: readonly T[], prepared: ReadonlySet<string>, id: (mail: T) => string): T[] {
  const eligible = mails.filter(mail => {
    const talk = mail.conversation || ''
    const wants = talk === 'antworten' || (!talk && mail.needsReply)
    return !mail.isSent && (mail.status === 'Offen' || mail.status === 'In Bearbeitung') && wants
  }).sort((a, b) => (b.received || '').localeCompare(a.received || ''))
  return eligible.slice(0, DRAFT_AHEAD_POOL).filter(mail => !prepared.has(id(mail))).slice(0, DRAFT_AHEAD_BATCH)
}
