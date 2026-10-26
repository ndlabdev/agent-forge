/**
 * Insights › Activity (docs/ACTIVITY_PLAN.md §10, direction B): what one
 * person did of one kind on one day is one line — counted when it touched
 * many things ("Made 8 agents"), told as what happened to the thing when it
 * touched one ("Eval · Mailer: made, saved 4 times, v2 → v5"). Every thing
 * is linked to where it lives in the app.
 */
import type { ActivityDay, ActivityItem, ActivityKind } from '~/types/activity'
import { cronToLabel } from '~/utils/cron'

export const ACTIVITY_KINDS: { value: ActivityKind, label: string, icon: string, tint: string }[] = [
  { value: 'agents', label: 'Agents', icon: 'i-lucide-bot', tint: 'text-blue-700 bg-blue-50 dark:text-blue-300 dark:bg-blue-950' },
  { value: 'knowledge', label: 'Knowledge', icon: 'i-lucide-library', tint: 'text-teal-700 bg-teal-50 dark:text-teal-300 dark:bg-teal-950' },
  { value: 'tools', label: 'Tools & connections', icon: 'i-lucide-plug', tint: 'text-orange-700 bg-orange-50 dark:text-orange-300 dark:bg-orange-950' },
  { value: 'automations', label: 'Schedules & webhooks', icon: 'i-lucide-calendar-clock', tint: 'text-violet-700 bg-violet-50 dark:text-violet-300 dark:bg-violet-950' },
  { value: 'access', label: 'Keys & access', icon: 'i-lucide-key-round', tint: 'text-amber-800 bg-amber-50 dark:text-amber-300 dark:bg-amber-950' },
  { value: 'team', label: 'Team', icon: 'i-lucide-users', tint: 'text-slate-700 bg-slate-100 dark:text-slate-300 dark:bg-slate-800' }
]
export const kindOf = (k: ActivityKind) => ACTIVITY_KINDS.find(x => x.value === k) ?? ACTIVITY_KINDS[0]!

/** A piece of a sentence: words, a link, or words in a tone. */
export interface Part { text: string, to?: string, tone?: 'error' | 'warning' | 'success', strong?: boolean }
type Tone = 'error' | 'warning'

interface EventWords {
  /** Counted: `{n}` for "3 agents" — lower case, past tense. */
  many: string
  noun: [string, string]
  /** A sentence of its own: `{t}` the thing (linked), `{a}` its agent, `{m.key}` a detail. */
  one?: string
  /** What happened to the thing, from all its changes of this type. */
  story?: (items: ActivityItem[]) => string
  tone?: Tone
  /** Its own summary already says who ("Carol joined as member"). */
  selfNamed?: boolean
  /** The thing is gone: no link. */
  gone?: boolean
  /** Counted by the things changed, not the changes ("saved 2 agents"). */
  byThing?: boolean
}

const AGENT: [string, string] = ['agent', 'agents']
const KB: [string, string] = ['knowledge base', 'knowledge bases']
const DOC: [string, string] = ['document', 'documents']
const TOOL: [string, string] = ['custom tool', 'custom tools']
const SERVER: [string, string] = ['MCP server', 'MCP servers']
const MCP_TOOL: [string, string] = ['tool', 'tools']
const SCHEDULE: [string, string] = ['schedule', 'schedules']
const WEBHOOK: [string, string] = ['webhook', 'webhooks']
const WIDGET: [string, string] = ['website widget', 'website widgets']
const SECRET: [string, string] = ['secret', 'secrets']
const KEY: [string, string] = ['API key', 'API keys']
const PROMPT: [string, string] = ['prompt', 'prompts']
const CHANGE: [string, string] = ['change', 'changes']
const TEST: [string, string] = ['test', 'tests']

function count(n: number, noun: [string, string]): string {
  return `${n} ${n === 1 ? noun[0] : noun[1]}`
}
const m = (a: ActivityItem, k: string) => a.metadata[k]
const versions = (items: ActivityItem[], key = 'version') => items.map(a => Number(m(a, key))).filter(Number.isFinite)
/** "added refunds.md", or "3 documents added". */
const each = (verb: string, noun: [string, string], key: string) => (items: ActivityItem[]) =>
  items.length === 1 && m(items[0]!, key) ? `${verb} ${String(m(items[0]!, key))}` : `${count(items.length, noun)} ${verb}`
const fixed = (s: string) => () => s

const EVENTS: Record<string, EventWords> = {
  'agent.created': { many: 'made {n}', noun: AGENT, one: 'made agent {t}', story: (i) => {
    const via = m(i[0]!, 'via')
    return via === 'gallery' ? 'added from the Gallery' : via === 'import' ? 'imported' : via === 'duplicate' ? 'made as a copy' : 'made'
  } },
  'agent.updated': { many: 'saved {n}', noun: AGENT, byThing: true, one: 'saved {t} as v{m.version}', story: (i) => {
    const v = versions(i)
    if (i.length === 1) return v.length ? `saved as v${v[0]}` : 'saved'
    return `saved ${i.length} times${v.length ? `, v${Math.min(...v)} → v${Math.max(...v)}` : ''}`
  } },
  'agent.rolled_back': { many: 'brought back {n}', noun: AGENT, one: 'brought {t} back to v{m.from_version}', story: i => `brought back to v${String(m(i.at(-1)!, 'from_version'))}` },
  'agent.trashed': { many: 'moved {n} to trash', noun: AGENT, story: fixed('moved to trash') },
  'agent.restored': { many: 'restored {n}', noun: AGENT, story: fixed('restored') },
  'agent.purged': { many: 'deleted {n} for good', noun: AGENT, story: fixed('deleted for good'), gone: true },
  'agent.shared': { many: 'shared {n}', noun: AGENT, story: i => i.length === 1 ? 'shared' : `shared ${i.length} times` },
  'agent.unshared': { many: 'stopped sharing {n}', noun: AGENT, story: fixed('stopped sharing') },
  'agent.optimized': { many: 'applied Auto-Optimize to {n}', noun: AGENT, one: 'applied an Auto-Optimize revision to {t} (v{m.version})', story: i => `Auto-Optimize applied (v${String(m(i.at(-1)!, 'version'))})` },
  'agent.memory_cleared': { many: 'cleared the memory of {n}', noun: AGENT, story: fixed('memory cleared') },
  'agent.published': { many: 'sent {n} to the Gallery', noun: AGENT, story: fixed('sent to the Gallery') },
  'eval.finished': { many: 'ran {n}', noun: TEST, one: 'tested {a} with {t}: {m.passed} of {m.total} passed', story: (i) => {
    const full = i.filter(a => Number(m(a, 'total')) > 0 && m(a, 'passed') === m(a, 'total')).length
    return `${count(i.length, TEST)} run, ${full} passed in full`
  } },
  'prompt.released': { many: 'made {n} live', noun: ['prompt version', 'prompt versions'], one: 'made v{m.version} of prompt {t} live', story: i => `v${Math.max(...versions(i))} made live` },
  'prompt.deleted': { many: 'deleted {n}', noun: PROMPT, story: fixed('deleted'), gone: true },
  'prompt.published': { many: 'sent {n} to the Gallery', noun: PROMPT, story: fixed('sent to the Gallery') },
  'kb.created': { many: 'made {n}', noun: KB, one: 'made the knowledge base {t}', story: fixed('made') },
  'kb.updated': { many: 'edited {n}', noun: KB, story: i => (i.some(a => m(a, 'from')) ? 'renamed' : 'edited') },
  'kb.deleted': { many: 'deleted {n}', noun: KB, story: fixed('deleted'), gone: true },
  'kb.made_personal': { many: 'took {n} out of the organization', noun: KB, story: fixed('taken out of the organization') },
  'kb.document_added': { many: 'added {n}', noun: DOC, one: 'added {m.filename} to {t}', story: each('added', DOC, 'filename') },
  'kb.document_replaced': { many: 'replaced {n}', noun: DOC, one: 'replaced {m.filename} in {t}', story: each('replaced', DOC, 'filename') },
  'kb.document_removed': { many: 'removed {n}', noun: DOC, one: 'removed {m.filename} from {t}', story: each('removed', DOC, 'filename') },
  'kb.document_failed': { many: '{n} failed to load', noun: DOC, one: '{m.filename} couldn\'t be loaded into {t}', tone: 'error',
    story: i => (i.length === 1 ? `${String(m(i[0]!, 'filename'))} failed to load` : `${count(i.length, DOC)} failed to load`) },
  'custom_tool.created': { many: 'made {n}', noun: TOOL, one: 'made custom tool {t}', story: fixed('made') },
  'custom_tool.updated': { many: 'edited {n}', noun: TOOL, story: fixed('edited') },
  'custom_tool.deleted': { many: 'deleted {n}', noun: TOOL, story: fixed('deleted'), gone: true },
  'custom_tool.unattended': { many: 'let {n} run without asking', noun: TOOL, tone: 'warning', story: fixed('runs without asking') },
  'mcp.connected': { many: 'connected {n}', noun: SERVER, one: 'connected MCP server {t}', story: fixed('connected') },
  'mcp.updated': { many: 'edited {n}', noun: SERVER, story: fixed('edited') },
  'mcp.removed': { many: 'removed {n}', noun: SERVER, story: fixed('removed'), gone: true },
  'mcp.signed_in': { many: 'signed in to {n}', noun: SERVER, story: fixed('signed in') },
  'mcp.signed_out': { many: 'signed out of {n}', noun: SERVER, story: fixed('signed out') },
  'mcp.tool_approved': { many: 'approved {n}', noun: MCP_TOOL, one: 'approved {m.tool} on {t}', story: each('approved', MCP_TOOL, 'tool') },
  'mcp.tool_disabled': { many: 'turned off {n}', noun: MCP_TOOL, one: 'turned off {m.tool} on {t}', story: each('turned off', MCP_TOOL, 'tool') },
  'mcp.tool_unattended': { many: 'let {n} run without asking', noun: MCP_TOOL, one: 'let {m.tool} on {t} run without asking', tone: 'warning',
    story: i => (i.length === 1 ? `${String(m(i[0]!, 'tool'))} runs without asking` : `${count(i.length, MCP_TOOL)} run without asking`) },
  'schedule.created': { many: 'added {n}', noun: SCHEDULE, one: 'added schedule {t} to {a}', story: i => (i.length === 1 ? `schedule ${scheduleName(i[0]!)} added` : `${count(i.length, SCHEDULE)} added`) },
  'schedule.updated': { many: 'edited {n}', noun: SCHEDULE, one: 'edited schedule {t} of {a}', story: fixed('schedule edited') },
  'schedule.paused': { many: 'paused {n}', noun: SCHEDULE, one: 'paused schedule {t} of {a}', story: i => (i.length === 1 ? `schedule ${scheduleName(i[0]!)} paused` : `${count(i.length, SCHEDULE)} paused`) },
  'schedule.resumed': { many: 'resumed {n}', noun: SCHEDULE, one: 'resumed schedule {t} of {a}', story: fixed('schedule resumed') },
  'schedule.deleted': { many: 'deleted {n}', noun: SCHEDULE, one: 'deleted schedule {t} of {a}', story: i => (i.length === 1 ? `schedule ${scheduleName(i[0]!)} deleted` : `${count(i.length, SCHEDULE)} deleted`), gone: true },
  'schedule.auto_paused': { many: '{n} paused by Heedpilot', noun: SCHEDULE, one: 'Heedpilot paused schedule {t} of {a}: {m.why}', tone: 'error', selfNamed: true,
    story: i => `schedule ${scheduleName(i[0]!)} paused by Heedpilot: ${String(m(i[0]!, 'why'))}` },
  'webhook.enabled': { many: 'turned on {n}', noun: WEBHOOK, one: 'turned on the webhook of {a}', story: fixed('webhook turned on') },
  'webhook.disabled': { many: 'turned off {n}', noun: WEBHOOK, one: 'turned off the webhook of {a}', story: fixed('webhook turned off') },
  'webhook.updated': { many: 'edited {n}', noun: WEBHOOK, one: 'edited the webhook of {a}', story: fixed('webhook edited') },
  'webhook.rotated': { many: 'made new trigger URLs for {n}', noun: WEBHOOK, one: 'made a new trigger URL for {a}', story: fixed('new trigger URL') },
  'webhook.callback_paused': { many: '{n} paused by Heedpilot', noun: WEBHOOK, one: 'Heedpilot paused the webhook callback of {a} after {m.failures} failed deliveries', tone: 'error', selfNamed: true,
    story: i => `webhook callback paused by Heedpilot after ${String(m(i[0]!, 'failures'))} failed deliveries` },
  'widget.created': { many: 'made {n}', noun: WIDGET, one: 'made a website widget for {a}', story: fixed('website widget made') },
  'widget.updated': { many: 'edited {n}', noun: WIDGET, one: 'edited the website widget of {a}', story: fixed('website widget edited') },
  'widget.enabled': { many: 'turned on {n}', noun: WIDGET, one: 'turned on the website widget of {a}', story: fixed('website widget turned on') },
  'widget.disabled': { many: 'turned off {n}', noun: WIDGET, one: 'turned off the website widget of {a}', story: fixed('website widget turned off') },
  'widget.rotated': { many: 'made new keys for {n}', noun: WIDGET, one: 'made a new key for the website widget of {a}', story: fixed('new widget key') },
  'widget.deleted': { many: 'deleted {n}', noun: WIDGET, one: 'deleted the website widget of {a}', story: fixed('website widget deleted') },
  'secret.created': { many: 'added {n}', noun: SECRET, one: 'added the secret {t}', story: fixed('added') },
  'secret.updated': { many: 'changed {n}', noun: SECRET, story: fixed('changed') },
  'secret.deleted': { many: 'deleted {n}', noun: SECRET, story: fixed('deleted'), gone: true },
  'secret.toggled': { many: 'turned {n} on or off', noun: SECRET, story: fixed('turned on or off') },
  'secret.made_personal': { many: 'took back {n} as personal', noun: SECRET, story: fixed('taken back as personal') },
  'api_key.created': { many: 'made {n}', noun: KEY, one: 'made API key {t}', story: fixed('made') },
  'api_key.rotated': { many: 'replaced {n}', noun: KEY, story: fixed('replaced') },
  'api_key.revoked': { many: 'revoked {n}', noun: KEY, story: fixed('revoked'), gone: true },
  'provider_key.added': { many: 'added {n}', noun: ['own AI key', 'own AI keys'], one: 'added your own {t} key' },
  'provider_key.removed': { many: 'removed {n}', noun: ['own AI key', 'own AI keys'], one: 'removed your own {t} key' },
  'member.joined': { many: '{n} joined', noun: ['person', 'people'], selfNamed: true },
  'member.left': { many: '{n} left', noun: ['person', 'people'], selfNamed: true },
  'member.invite_declined': { many: '{n} declined', noun: ['invitation', 'invitations'], selfNamed: true }
}

const ERRORS = new Set(['kb.document_failed', 'schedule.auto_paused', 'webhook.callback_paused'])
const words = (e: string): EventWords | undefined => EVENTS[e]
const capitalize = (s: string) => s.charAt(0).toUpperCase() + s.slice(1)

function scheduleName(a: ActivityItem): string {
  const cron = m(a, 'cron')
  if (!cron || a.target_name !== cron) return a.target_name ?? 'a schedule'
  const label = cronToLabel(String(cron)) // "Every day at 09:00" → "every day at 09:00" mid-sentence
  return label === cron ? label : label.charAt(0).toLowerCase() + label.slice(1)
}

/** The thing's name; an unnamed schedule's is when it runs. */
function nameOf(a: ActivityItem): string {
  return a.target_type === 'schedule' ? scheduleName(a) : (a.target_name ?? 'it')
}

/** Where a change's thing lives in the app (none when it's gone). */
export function activityLink(a: ActivityItem): string | undefined {
  if (words(a.event_type)?.gone) return undefined
  const id = a.target_id
  switch (a.target_type) {
    case 'agent':
      return id ? `/agents/${id}${a.event_type === 'agent.updated' || a.event_type === 'agent.rolled_back' ? '#versions' : ''}` : undefined
    case 'knowledge_base': return id ? `/knowledge-bases/${id}` : undefined
    case 'custom_tool': return id ? `/custom-tools/${id}` : undefined
    case 'mcp_server': return id ? `/mcp-servers/${id}` : undefined
    case 'prompt': return id ? `/prompt-library/${id}` : undefined
    case 'schedule': return a.agent_id ? `/agents/${a.agent_id}#schedules` : undefined
    case 'webhook': return a.agent_id ? `/agents/${a.agent_id}#webhooks` : undefined
    case 'widget': return a.agent_id ? `/agents/${a.agent_id}#widget` : undefined
    case 'eval': return a.agent_id ? `/agents/${a.agent_id}#evals` : undefined
    case 'secret': return '/settings/secrets'
    case 'api_key': return '/settings/developer'
    case 'provider_key': return '/settings/api-keys'
    case 'member': case 'invitation': case 'org': return '/settings/organization'
    default: return undefined
  }
}

function agentPart(a: ActivityItem): Part {
  const name = String(a.metadata.agent ?? (a.target_type === 'agent' ? a.target_name : null) ?? 'an agent')
  return { text: name, to: a.agent_id ? `/agents/${a.agent_id}` : undefined, strong: true }
}

function toneOf(a: ActivityItem): Tone | undefined {
  if (ERRORS.has(a.event_type)) return 'error'
  if (a.event_type === 'eval.finished' && (Number(m(a, 'regressed')) > 0 || m(a, 'status') === 'failed')) return 'error'
  return words(a.event_type)?.tone
}

/** One change as a sentence of its own. */
export function lineParts(a: ActivityItem): Part[] {
  const w = words(a.event_type)
  const target: Part = { text: nameOf(a), to: activityLink(a), strong: true }
  const template = w ? (w.one ?? w.many.replace('{n}', `${w.noun[0]} {t}`)) : null
  if (!template) return [{ text: a.summary }] // an older kind of line: as it was recorded
  const tone = toneOf(a)
  const parts: Part[] = []
  for (const piece of template.split(/(\{t\}|\{a\}|\{m\.[a-z_]+\})/)) {
    if (!piece) continue
    if (piece === '{t}') parts.push(target)
    else if (piece === '{a}') parts.push(agentPart(a))
    else if (piece.startsWith('{m.')) parts.push({ text: String(a.metadata[piece.slice(3, -1)] ?? '?') })
    else parts.push({ text: piece })
  }
  if (tone) parts.forEach(p => (p.tone = tone))
  return parts
}

// ── Things and groups ────────────────────────────────────────

/** One thing a group changed, and what happened to it. */
export interface ActivityThing {
  key: string
  items: ActivityItem[] // oldest first
  name: string
  to?: string
}

export interface ActivityGroup {
  key: string
  day: string
  items: ActivityItem[] // newest first
  actor: string
  actorId: string
  kind: ActivityKind
  first: string // oldest
  last: string // newest
  tone?: Tone
  things: ActivityThing[]
}

/** A local YYYY-MM-DD: the viewer's day of a moment. */
export function localDay(iso: string): string {
  const d = new Date(iso)
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`
}

/** What a change is about: its agent for agents and automations (a test, a
 * schedule, a webhook are the agent's), else the thing it names. */
function thingKey(a: ActivityItem): string {
  if (a.agent_id && (a.kind === 'agents' || a.kind === 'automations') && a.target_type !== 'prompt') return `agent:${a.agent_id}`
  if (a.kind === 'team') return `line:${a.id}`
  return a.target_id ? `${a.target_type}:${a.target_id}` : `line:${a.id}`
}

function thingOf(key: string, items: ActivityItem[]): ActivityThing {
  const last = items.at(-1)!
  if (key.startsWith('agent:')) {
    const own = [...items].reverse().find(a => a.target_type === 'agent')
    const gone = items.some(a => a.event_type === 'agent.purged')
    return { key, items, name: String(own?.target_name ?? last.metadata.agent ?? 'an agent'), to: gone ? undefined : `/agents/${last.agent_id}` }
  }
  return { key, items, name: nameOf(last), to: activityLink(last) }
}

/** One person's changes of one kind on one day: one group, newest first. */
export function groupActivity(items: ActivityItem[]): ActivityGroup[] {
  const groups = new Map<string, ActivityGroup>()
  for (const a of items) {
    const day = localDay(a.created_at)
    const key = `${day}|${a.actor_id}|${a.kind}`
    const g = groups.get(key)
    if (g) {
      g.items.push(a)
      g.first = a.created_at
    } else {
      groups.set(key, { key: a.id, day, items: [a], actor: a.actor_name ?? 'Someone', actorId: a.actor_id, kind: a.kind, first: a.created_at, last: a.created_at, things: [] })
    }
  }
  for (const g of groups.values()) {
    const tones = g.items.map(toneOf)
    g.tone = tones.includes('error') ? 'error' : tones.includes('warning') ? 'warning' : undefined
    const byThing = new Map<string, ActivityItem[]>()
    for (const a of [...g.items].reverse()) byThing.set(thingKey(a), [...(byThing.get(thingKey(a)) ?? []), a])
    g.things = [...byThing].map(([k, its]) => thingOf(k, its))
  }
  return [...groups.values()]
}

/** What happened to one thing: "Eval · Mailer: made, saved 4 times, v2 → v5
 * and 15 tests run, 8 passed in full" — or, for a single change, its own sentence. */
export function thingParts(t: ActivityThing): Part[] {
  if (t.items.length === 1) return lineParts(t.items[0]!)
  const order: string[] = []
  const byType = new Map<string, ActivityItem[]>()
  for (const a of t.items) {
    if (!byType.has(a.event_type)) order.push(a.event_type)
    byType.set(a.event_type, [...(byType.get(a.event_type) ?? []), a])
  }
  const said = order.map((e) => {
    const its = byType.get(e)!
    const w = words(e)
    return { text: w?.story ? w.story(its) : count(its.length, CHANGE), tone: its.map(toneOf).find(Boolean) }
  })
  const parts: Part[] = [{ text: t.name, to: t.to, strong: true }, { text: ': ' }]
  said.forEach((s, i) => {
    if (i) parts.push({ text: i === said.length - 1 ? ' and ' : ', ' })
    parts.push({ text: s.text, tone: s.tone })
  })
  return parts
}

/** A group's headline: its one thing's story, or what was done, counted. */
export function groupParts(g: ActivityGroup): Part[] {
  if (g.things.length === 1) return thingParts(g.things[0]!)
  const order: string[] = []
  const byType = new Map<string, ActivityItem[]>()
  for (const a of [...g.items].reverse()) {
    if (!byType.has(a.event_type)) order.push(a.event_type)
    byType.set(a.event_type, [...(byType.get(a.event_type) ?? []), a])
  }
  const parts: Part[] = []
  order.forEach((e, i) => {
    const its = byType.get(e)!
    const w = words(e)
    const n = w?.byThing ? new Set(its.map(thingKey)).size : its.length
    if (i) parts.push({ text: ' · ' })
    parts.push({ text: w ? w.many.replace('{n}', count(n, w.noun)) : count(n, CHANGE), tone: its.map(toneOf).find(Boolean) })
  })
  return parts
}

/** Under a counted headline: the things with more to tell, one each; the
 * ones only made (or only changed once the same way) named together. */
export interface DetailRow { key: string, parts: Part[] }
export function groupDetails(g: ActivityGroup): DetailRow[] {
  if (g.things.length === 1) return []
  const rows: DetailRow[] = []
  const plain = new Map<string, ActivityThing[]>()
  for (const t of g.things) {
    const w = words(t.items[0]!.event_type)
    // Only a change whose sentence ends with the thing reads well as a name in a list.
    if (t.items.length === 1 && w && (!w.one || w.one.endsWith('{t}'))) plain.set(t.items[0]!.event_type, [...(plain.get(t.items[0]!.event_type) ?? []), t])
    else rows.push({ key: t.key, parts: thingParts(t) })
  }
  for (const [e, ts] of plain) {
    if (ts.length === 1) {
      rows.push({ key: ts[0]!.key, parts: lineParts(ts[0]!.items[0]!) })
      continue
    }
    const w = words(e)!
    const label = capitalize(w.many.replace('{n}', '').replace(/\s+/g, ' ').trim()) || capitalize(w.noun[1])
    const names = new Map<string, { t: ActivityThing, n: number }>()
    for (const t of ts) names.set(t.name, { t: names.get(t.name)?.t ?? t, n: (names.get(t.name)?.n ?? 0) + 1 })
    const parts: Part[] = [{ text: `${label}: ` }]
    ;[...names.values()].forEach(({ t, n }, i) => {
      if (i) parts.push({ text: ', ' })
      parts.push({ text: t.name, to: t.to })
      if (n > 1) parts.push({ text: ` ×${n}` })
    })
    rows.push({ key: `names:${e}`, parts })
  }
  return rows
}

/** A group whose every change is one kind that names its thing ("added 2
 * secrets"): one line with the names, nothing under it. */
export function groupLine(g: ActivityGroup): { parts: Part[], details: DetailRow[] } {
  const details = groupDetails(g)
  const types = new Set(g.items.map(a => a.event_type))
  const only = details.length === 1 && details[0]!.key.startsWith('names:') && types.size === 1
  if (!only) return { parts: groupParts(g), details }
  const names = details[0]!.parts.slice(1) // without its "Made: " label
  return { parts: [...groupParts(g), { text: ': ' }, ...names], details: [] }
}

/** Who did it, unless the line says so itself (or it's your own space). */
export function showsActor(g: ActivityGroup, inOrg: boolean): boolean {
  return inOrg && !g.items.every(i => words(i.event_type)?.selfNamed)
}

/** The first word upper case when the line doesn't start with a name. */
export function sentence(parts: Part[], afterName: boolean): Part[] {
  // A name stays as it is written ("zz version probe").
  if (afterName || !parts.length || parts[0]!.to || parts[0]!.strong) return parts
  const [first, ...rest] = parts
  return [{ ...first!, text: capitalize(first!.text) }, ...rest]
}

// ── Time ─────────────────────────────────────────────────────

const CLOCK: Intl.DateTimeFormatOptions = { hour: 'numeric', minute: '2-digit' }

export function clock(iso: string): string {
  return new Date(iso).toLocaleTimeString(undefined, CLOCK)
}

/** "2:10 PM" or "1:57 – 7:15 PM", AM / PM said once. */
export function groupTime(g: Pick<ActivityGroup, 'first' | 'last'>): string {
  const a = clock(g.first)
  const b = clock(g.last)
  if (a === b) return a
  const fmt = new Intl.DateTimeFormat(undefined, CLOCK)
  const period = (iso: string) => fmt.formatToParts(new Date(iso)).find(p => p.type === 'dayPeriod')?.value
  const p = period(g.first)
  return p && p === period(g.last) ? `${a.replace(p, '').trim()} – ${b}` : `${a} – ${b}`
}

function dateLabel(day: string): string {
  const [y, mo, d] = day.split('-').map(Number)
  return new Date(y!, mo! - 1, d!).toLocaleDateString(undefined, { weekday: 'short', month: 'short', day: 'numeric' })
}

/** "Today", "Yesterday", or "Wed, Oct 14". */
export function dayTitle(day: string, now = new Date()): string {
  if (day === localDay(now.toISOString())) return 'Today'
  if (day === localDay(new Date(now.getTime() - 86_400_000).toISOString())) return 'Yesterday'
  return dateLabel(day)
}

/** "Oct 16 – Today", "Oct 20 – 22", "Oct 22". */
export function rangeTitle(from: string, to: string, now = new Date()): string {
  const short = (day: string) => {
    const [y, mo, d] = day.split('-').map(Number)
    return new Date(y!, mo! - 1, d!).toLocaleDateString(undefined, { month: 'short', day: 'numeric' })
  }
  const end = dayTitle(to, now)
  if (from === to) return /^(Today|Yesterday)$/.test(end) ? end : short(to)
  return `${short(from)} – ${/^(Today|Yesterday)$/.test(end) ? end : short(to)}`
}

/** "41 runs · 14 failed" pieces; "No runs". */
export function runsText(day: Pick<ActivityDay, 'runs' | 'succeeded'> | undefined): string {
  if (!day?.runs) return 'No runs'
  if (day.succeeded === day.runs) return day.runs === 1 ? '1 run, succeeded' : `${day.runs} runs, all succeeded`
  return count(day.runs, ['run', 'runs'])
}
