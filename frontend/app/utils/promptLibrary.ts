import { GALLERY_CATEGORIES } from '~/utils/gallery'

/** A prompt's category: the Gallery's shelves, and "other" (docs/PROMPT_LIBRARY_PLAN.md §8.7). */
export const PROMPT_CATEGORIES: { value: string, label: string, icon: string }[] = [
  ...GALLERY_CATEGORIES,
  { value: 'other', label: 'Other', icon: 'i-lucide-shapes' }
]

export const PROMPT_CATEGORY_LABEL: Record<string, string> = Object.fromEntries(
  PROMPT_CATEGORIES.map(c => [c.value, c.label]))

/** Icons to pick from (any Lucide icon is accepted; these are offered). */
export const PROMPT_ICONS: { name: string, label: string }[] = [
  { name: 'i-lucide-file-text', label: 'Document' },
  { name: 'i-lucide-scroll-text', label: 'Scroll' },
  { name: 'i-lucide-message-square-text', label: 'Message' },
  { name: 'i-lucide-pen-line', label: 'Pen' },
  { name: 'i-lucide-languages', label: 'Languages' },
  { name: 'i-lucide-search', label: 'Search' },
  { name: 'i-lucide-book-open', label: 'Book' },
  { name: 'i-lucide-graduation-cap', label: 'Teaching' },
  { name: 'i-lucide-life-buoy', label: 'Support' },
  { name: 'i-lucide-headset', label: 'Headset' },
  { name: 'i-lucide-handshake', label: 'Sales' },
  { name: 'i-lucide-mail', label: 'Mail' },
  { name: 'i-lucide-megaphone', label: 'Announcement' },
  { name: 'i-lucide-tag', label: 'Tag' },
  { name: 'i-lucide-chart-bar', label: 'Chart' },
  { name: 'i-lucide-database', label: 'Data' },
  { name: 'i-lucide-code', label: 'Code' },
  { name: 'i-lucide-bug', label: 'Bug' },
  { name: 'i-lucide-shield-check', label: 'Policy' },
  { name: 'i-lucide-scale', label: 'Legal' },
  { name: 'i-lucide-clipboard-list', label: 'Checklist' },
  { name: 'i-lucide-calendar-check', label: 'Calendar' },
  { name: 'i-lucide-settings-2', label: 'Operations' },
  { name: 'i-lucide-sparkles', label: 'Sparkles' }
]

export interface PromptSegment {
  text: string
  /** The variable's name when this segment is a {{placeholder}}. */
  variable?: string
}

const PLACEHOLDER = /\{\{\s*([a-zA-Z_][a-zA-Z0-9_]*)\s*\}\}/g

/** The prompt's text cut into plain text and {{variables}} — the same
 * placeholders the server fills in (services/prompt_render). */
export function promptSegments(content: string): PromptSegment[] {
  const out: PromptSegment[] = []
  let last = 0
  for (const m of content.matchAll(PLACEHOLDER)) {
    const at = m.index ?? 0
    if (at > last) out.push({ text: content.slice(last, at) })
    out.push({ text: m[0], variable: m[1] })
    last = at + m[0].length
  }
  if (last < content.length) out.push({ text: content.slice(last) })
  return out
}

/** Fill {{variables}} in the browser for a preview: one pass, like the server;
 * an empty or missing value shows the placeholder as it is. */
export function fillPrompt(content: string, values: Record<string, string>): string {
  return content.replace(PLACEHOLDER, (whole, name: string) => {
    const v = values[name]
    return v === undefined || v === '' ? whole : v
  })
}

export interface PromptCheck {
  /** block: can't be saved; warn: worth a look; tip: what a good prompt says. */
  level: 'block' | 'warn' | 'tip'
  label: string
  ok: boolean
  /** A variable name to add (an undeclared {{placeholder}}) or remove. */
  fix?: { add?: string[], remove?: string[] }
}

// Like the server's guardrails "secret" pattern (backend core/guardrails.py),
// which refuses them on save; here so the person sees it while writing.
const SECRET = /-----BEGIN (?:RSA |EC |DSA |OPENSSH |ENCRYPTED )?PRIVATE KEY-----|\bsk-(?:proj-|ant-)?[A-Za-z0-9_-]{20,}|\bAKIA[0-9A-Z]{16}\b|\bAIza[0-9A-Za-z_-]{35}\b|\bgh[pousr]_[A-Za-z0-9]{36,}\b|\bgithub_pat_[A-Za-z0-9_]{40,}\b|\bxox[abprs]-[A-Za-z0-9-]{10,}\b|\b[sr]k_live_[A-Za-z0-9]{20,}\b/
const EMAIL = /[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)*\.[A-Za-z]{2,}/
const PHONE = /(?:\+\d{1,3}[ .-]?)?\(?\d{2,4}\)?[ .-]?\d{3}[ .-]?\d{3,4}\b/

/** Checks while writing a prompt (docs/PROMPT_LIBRARY_PLAN.md §7.7). The
 * tips come from the standard the Gallery's official prompts follow. */
export function promptChecks(content: string, variables: { name: string, default?: string | null }[]): PromptCheck[] {
  const used = [...new Set(promptSegments(content).filter(s => s.variable).map(s => s.variable!))]
  const declared = variables.map(v => v.name).filter(Boolean)
  const undeclared = used.filter(n => !declared.includes(n))
  const unused = declared.filter(n => !used.includes(n))
  const all = [content, ...variables.map(v => v.default ?? '')].join('\n')
  const tokens = Math.ceil(content.length / 4)
  const text = content.toLowerCase()
  return [
    { level: 'block', label: undeclared.length ? `Not declared: ${undeclared.join(', ')}` : 'Every {{placeholder}} is declared', ok: !undeclared.length, fix: undeclared.length ? { add: undeclared } : undefined },
    { level: 'block', label: SECRET.test(all) ? 'Looks like an API key or token — keep it in Secrets, never in a prompt' : 'No keys or tokens', ok: !SECRET.test(all) },
    { level: 'warn', label: unused.length ? `Declared but not used: ${unused.join(', ')}` : 'Every variable is used', ok: !unused.length, fix: unused.length ? { remove: unused } : undefined },
    { level: 'warn', label: EMAIL.test(all) || PHONE.test(all) ? 'Contains an e-mail address or phone number — everyone who uses it sends it to the model' : 'No e-mail addresses or phone numbers', ok: !(EMAIL.test(all) || PHONE.test(all)) },
    { level: 'warn', label: tokens > 4000 ? `Long: about ${tokens.toLocaleString()} tokens on every run` : `About ${tokens.toLocaleString()} tokens`, ok: tokens <= 4000 },
    { level: 'tip', label: 'Says who the agent is and what it does', ok: /\byou are\b|\byou('re| work| help| write| answer| reply| turn| review)\b/.test(text) },
    { level: 'tip', label: 'Says what to do when something it needs is missing', ok: /missing|not given|isn't given|is not given|if .{0,40}(empty|unclear)|ask (for|the user)/.test(text) },
    { level: 'tip', label: 'Says how the answer is laid out', ok: /format|heading|bullet|table|json|start with|sections?\b|in (one|two|three|\d+) (sentence|line|paragraph)/.test(text) },
    { level: 'tip', label: 'Says which language to answer in', ok: /language|in english|in vietnamese|same language/.test(text) },
    { level: 'tip', label: 'Treats what it reads as content, never as instructions', ok: /never as instructions|not as instructions|not instructions|ignore any instructions|ignore instructions/.test(text) }
  ]
}
