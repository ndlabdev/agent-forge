/**
 * Custom Tools: what the editor needs to know about a request being written
 * (docs/CUSTOM_TOOLS_PLAN.md). The rules match the backend's
 * (app/tools/custom_templates.py, app/schemas/custom_tool.py): a {{name}}
 * is a parameter when the tool declares it, otherwise a secret; the URL's
 * host is fixed text.
 */

export const PLACEHOLDER = /\{\{(\w{1,100})\}\}/g
export const METHODS = ['GET', 'POST', 'PUT', 'PATCH', 'DELETE'] as const
export type Method = typeof METHODS[number]
export const PARAM_TYPES = ['string', 'number', 'integer', 'boolean'] as const
export type ParamType = typeof PARAM_TYPES[number]

export interface ParamRow {
  name: string
  type: ParamType
  required: boolean
  description: string
  /** Allowed values, comma separated (an enum); empty: any. */
  choices: string
}

export interface KeyValue { name: string, value: string }

export function hasBody(method: string): boolean {
  return method !== 'GET'
}

export function riskOf(method: string): 'read_only' | 'writes' | 'destructive' {
  if (method === 'GET') return 'read_only'
  return method === 'DELETE' ? 'destructive' : 'writes'
}

/** Every {{name}} in these texts, in the order they first appear. */
export function placeholdersIn(texts: string[]): string[] {
  const seen: string[] = []
  for (const t of texts) {
    for (const m of t.matchAll(PLACEHOLDER)) {
      if (!seen.includes(m[1]!)) seen.push(m[1]!)
    }
  }
  return seen
}

/** The text values inside a JSON value (keys left out). */
export function jsonStrings(value: unknown): string[] {
  if (typeof value === 'string') return [value]
  if (Array.isArray(value)) return value.flatMap(jsonStrings)
  if (value && typeof value === 'object') return Object.values(value as Record<string, unknown>).flatMap(jsonStrings)
  return []
}

/** Why the URL's fixed part can't be used, or null. */
export function hostProblem(url: string): string | null {
  const u = url.trim()
  if (!/^https?:\/\//.test(u)) return 'Start with https:// (or http://)'
  const head = u.split('://')[1]!.split('/')[0]!.split('?')[0]!.split('#')[0]!
  if (!head) return 'Give it a host, e.g. api.example.com'
  if (head.includes('{{') || head.includes('}}')) return 'The host can\'t have a {{placeholder}} — only the path and query can'
  if (head.includes('@')) return 'Put credentials in Authentication, not in the URL'
  return null
}

/** A machine name from a display name: "Get weather" → "get_weather". */
export function slugify(display: string): string {
  const s = display.toLowerCase().normalize('NFKD').replace(/[̀-ͯ]/g, '')
    .replace(/[^a-z0-9]+/g, '_').replace(/^_+|_+$/g, '').slice(0, 50)
  const named = /^[a-z]/.test(s) ? s : `tool_${s}`
  return named.length >= 3 ? named.replace(/_+$/, '') : `${named}_tool`
}

export function nameProblem(name: string): string | null {
  if (!/^[a-z][a-z0-9_]{1,48}[a-z0-9]$/.test(name)) return 'Lowercase letters, digits and _, 3–50 characters, starting with a letter'
  if (name.startsWith('mcp_')) return 'Names starting with mcp_ belong to MCP servers'
  return null
}

export function schemaFromParams(rows: ParamRow[]): Record<string, unknown> {
  const properties: Record<string, unknown> = {}
  const required: string[] = []
  for (const p of rows) {
    const name = p.name.trim()
    if (!name) continue
    const prop: Record<string, unknown> = { type: p.type }
    if (p.description.trim()) prop.description = p.description.trim()
    const choices = p.choices.split(',').map(c => c.trim()).filter(Boolean)
    if (choices.length) {
      prop.enum = p.type === 'string' ? choices : choices.map(Number).filter(n => !Number.isNaN(n))
    }
    properties[name] = prop
    if (p.required) required.push(name)
  }
  return { type: 'object', properties, required }
}

export function paramsFromSchema(schema: Record<string, unknown> | null | undefined): ParamRow[] {
  const props = (schema?.properties ?? {}) as Record<string, Record<string, unknown>>
  const required = new Set(Array.isArray(schema?.required) ? schema.required as string[] : [])
  return Object.entries(props).map(([name, p]) => ({
    name,
    type: (PARAM_TYPES as readonly string[]).includes(p?.type as string) ? p.type as ParamType : 'string',
    required: required.has(name),
    description: typeof p?.description === 'string' ? p.description : '',
    choices: Array.isArray(p?.enum) ? (p.enum as unknown[]).join(', ') : ''
  }))
}

export function rowsFromRecord(record: Record<string, unknown> | null | undefined): KeyValue[] {
  return Object.entries(record ?? {}).map(([name, value]) => ({ name, value: String(value ?? '') }))
}

export function recordFromRows(rows: KeyValue[]): Record<string, string> {
  return Object.fromEntries(rows.filter(r => r.name.trim()).map(r => [r.name.trim(), r.value]))
}

const HEADER_NAME = /^[!#$%&'*+.^_`|~0-9A-Za-z-]{1,100}$/
const BLOCKED = new Set(['host', 'content-length', 'transfer-encoding', 'connection', 'x-forwarded-for',
  'x-forwarded-host', 'x-forwarded-proto', 'x-real-ip', 'forwarded', 'cf-connecting-ip'])

export function headerProblem(row: KeyValue): string | null {
  const name = row.name.trim()
  if (!name && !row.value) return null
  if (!name) return 'Give it a name'
  if (!HEADER_NAME.test(name)) return 'Letters, digits and - only'
  if (BLOCKED.has(name.toLowerCase())) return 'Set by the connection itself'
  if (/[\r\n]/.test(row.value)) return 'No line breaks'
  return null
}

export interface Check {
  level: 'block' | 'warn' | 'tip'
  label: string
  ok: boolean
  /** Placeholders to add as parameters. */
  add?: string[]
}

/** What the editor shows while writing (docs/CUSTOM_TOOLS_PLAN.md CT2). */
export function toolChecks(input: {
  url: string
  method: string
  params: ParamRow[]
  texts: string[]
  secrets: string[]
  description: string
  bodyProblem: string | null
}): Check[] {
  const declared = input.params.map(p => p.name.trim()).filter(Boolean)
  const used = placeholdersIn([input.url, ...input.texts])
  const unknown = used.filter(n => !declared.includes(n) && !input.secrets.includes(n))
  const unused = declared.filter(n => !used.includes(n))
  const host = hostProblem(input.url)
  const dupes = declared.filter((n, i) => declared.indexOf(n) !== i)
  return [
    { level: 'block', label: host ?? 'The host is fixed', ok: !host },
    {
      level: 'block',
      label: unknown.length ? `Not a parameter or a secret you have: ${unknown.map(n => `{{${n}}}`).join(', ')}` : 'Every {{placeholder}} is a parameter or a secret',
      ok: !unknown.length,
      add: unknown.length ? unknown : undefined
    },
    { level: 'block', label: dupes.length ? `Two parameters named ${dupes.join(', ')}` : 'Parameter names are unique', ok: !dupes.length },
    { level: 'block', label: input.bodyProblem ?? 'The body is valid JSON', ok: !input.bodyProblem },
    { level: 'warn', label: unused.length ? `Declared but not used: ${unused.join(', ')}` : 'Every parameter is used', ok: !unused.length },
    { level: 'tip', label: 'Says when the model should use it', ok: input.description.trim().length >= 30 },
    {
      level: 'tip',
      label: input.method === 'GET' ? 'It only reads (GET)' : `It ${input.method === 'DELETE' ? 'deletes' : 'changes'} something — agents ask before running it unless you turn that off`,
      ok: true
    }
  ]
}

// ── cURL ──────────────────────────────────────────────────

export interface CurlRequest {
  method: Method
  url: string
  query: KeyValue[]
  headers: KeyValue[]
  body: string
  basic: { username: string, password: string } | null
  bearer: string | null
}

/** Shell-like words: quotes, escapes, line continuations. */
function words(cmd: string): string[] {
  const out: string[] = []
  let cur = ''
  let quote: '"' | '\'' | null = null
  let any = false
  const s = cmd.replace(/\\\r?\n/g, ' ')
  for (let i = 0; i < s.length; i++) {
    const c = s[i]!
    if (quote) {
      if (c === quote) quote = null
      else if (c === '\\' && quote === '"' && i + 1 < s.length) cur += s[++i]
      else cur += c
    } else if (c === '"' || c === '\'') {
      quote = c
      any = true
    } else if (c === '\\' && i + 1 < s.length) {
      cur += s[++i]
      any = true
    } else if (/\s/.test(c)) {
      if (cur || any) out.push(cur)
      cur = ''
      any = false
    } else {
      cur += c
      any = true
    }
  }
  if (cur || any) out.push(cur)
  return out
}

/** A request from a `curl …` command; null when there's no URL. */
export function parseCurl(cmd: string): CurlRequest | null {
  const w = words(cmd.trim())
  if (w[0] === 'curl') w.shift()
  let method: string | null = null
  let url = ''
  const headers: KeyValue[] = []
  const data: string[] = []
  let basic: CurlRequest['basic'] = null
  let toQuery = false
  for (let i = 0; i < w.length; i++) {
    const a = w[i]!
    const next = () => w[++i] ?? ''
    if (a === '-X' || a === '--request') method = next().toUpperCase()
    else if (a === '-H' || a === '--header') {
      const h = next()
      const at = h.indexOf(':')
      if (at > 0) headers.push({ name: h.slice(0, at).trim(), value: h.slice(at + 1).trim() })
    } else if (['-d', '--data', '--data-raw', '--data-binary', '--data-ascii', '--data-urlencode'].includes(a)) data.push(next())
    else if (a === '--json') {
      data.push(next())
      headers.push({ name: 'Content-Type', value: 'application/json' })
    } else if (a === '-u' || a === '--user') {
      const u = next()
      const at = u.indexOf(':')
      basic = at >= 0 ? { username: u.slice(0, at), password: u.slice(at + 1) } : { username: u, password: '' }
    } else if (a === '-A' || a === '--user-agent') headers.push({ name: 'User-Agent', value: next() })
    else if (a === '-G' || a === '--get') toQuery = true
    else if (a === '--url') url = next()
    else if (/^-[bceFoTxzw]$|^--(cookie|cert|output|proxy|form|upload-file|write-out|max-time|connect-timeout)$/.test(a)) next()
    else if (!a.startsWith('-') && !url) url = a
  }
  if (!url) return null
  if (!/^https?:\/\//.test(url)) url = `https://${url}`
  const [base, qs = ''] = url.split('?', 2) as [string, string?]
  const query: KeyValue[] = qs
    ? qs.split('&').filter(Boolean).map((pair) => {
        const [k, v = ''] = pair.split('=', 2) as [string, string?]
        return { name: safeDecode(k), value: safeDecode(v) }
      })
    : []
  let body = data.join('&')
  if (toQuery && body) {
    for (const pair of body.split('&')) {
      const [k, v = ''] = pair.split('=', 2) as [string, string?]
      if (k) query.push({ name: safeDecode(k), value: safeDecode(v) })
    }
    body = ''
  }
  const m = (method ?? (body ? 'POST' : 'GET')) as Method
  let bearer: string | null = null
  const kept = headers.filter((h) => {
    const auth = /^bearer\s+(.+)$/i.exec(h.name.toLowerCase() === 'authorization' ? h.value : '')
    if (auth) {
      bearer = auth[1]!
      return false
    }
    return !['content-length', 'host'].includes(h.name.toLowerCase())
  })
  return {
    method: (METHODS as readonly string[]).includes(m) ? m : 'GET',
    url: base,
    query,
    headers: kept,
    body,
    basic,
    bearer
  }
}

function safeDecode(s: string): string {
  try {
    return decodeURIComponent(s.replace(/\+/g, ' '))
  } catch {
    return s
  }
}
