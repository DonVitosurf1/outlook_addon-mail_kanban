/** Ablageregeln als Textzeile `domain:firma.de → /Projekte/A` oder `max@firma.de → /Projekte/A`. */
export type RuleKind='sender'|'domain'

/** Art und Wert einer Regel: `sender:`/`domain:`-Präfix, sonst entscheidet ein `@` im Text. Wert klein, ohne führendes `@`. */
export function ruleTarget(match:string):{kind:RuleKind;value:string} {
  const raw=match.trim().toLowerCase()
  const kind:RuleKind=raw.startsWith('sender:')?'sender':raw.startsWith('domain:')?'domain':raw.includes('@')&&!raw.startsWith('@')?'sender':'domain'
  return {kind,value:raw.replace(/^(sender:|domain:)/,'').trim().replace(/^@/,'')}
}

/** Prüft eine Editorzeile. Eine Regel ohne Wert oder mit unvollständiger Adresse würde nie sinnvoll treffen. */
export function parseRuleLine(line:string,allowed:(folder:string)=>boolean):{match:string;folder:string}|{error:string} {
  const fields=line.split(/→|->/).map(s=>s.trim())
  if(fields.length!==2)return {error:'Pfeil → fehlt'}
  const [match,folder]=fields
  const {kind,value}=ruleTarget(match)
  if(!value)return {error:'Wert fehlt'}
  if(kind==='domain'&&!/^[^@\s]+\.[^@\s.]+$/.test(value))return {error:'Domain braucht einen Punkt'}
  if(kind==='sender'&&!/^[^@\s]+@[^@\s]+\.[^@\s.]+$/.test(value))return {error:'Absenderadresse unvollständig'}
  if(!allowed(folder))return {error:'Zielordner unbekannt'}
  return {match,folder}
}
