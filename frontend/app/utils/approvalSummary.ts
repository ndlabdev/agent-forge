/**
 * What a tool call waiting for approval will do, as a person reads it
 * (docs/APPROVAL_CARD_PLAN.md, direction A): one sentence, the fields that
 * matter with labels, and why it asks — said once, in the words of whoever
 * asked (the browser, guardrails). The call's input as stored stays one click
 * away (the card's "Show details").
 */

export interface ApprovalField {
  label: string
  value: string
  /** Long text (a message, a body): its own scrolling box. */
  long?: boolean
  /** A URL, code or JSON: monospace. */
  mono?: boolean
}

export interface ApprovalReason {
  /** browser: a click or form it can't take back · guardrails: what the run read · other: a tool's own reason */
  source: 'browser' | 'guardrails' | 'other'
  text: string
}

export interface ApprovalSummary {
  sentence: string
  fields: ApprovalField[]
  reason: ApprovalReason | null
}

/** How core/engine stores a credential found in a tool call. */
export const REDACTED = '***REDACTED***'

type Input = Record<string, unknown>

const LONG = 90

function str(value: unknown): string {
  if (value === undefined || value === null) return ''
  if (value === REDACTED) return 'hidden'
  if (typeof value === 'string') return value
  if (typeof value === 'number' || typeof value === 'boolean') return String(value)
  return JSON.stringify(value, (_k, v) => (v === REDACTED ? 'hidden' : v), 2)
}

function field(label: string, value: unknown, opts: Partial<ApprovalField> = {}): ApprovalField | null {
  const text = str(value).trim()
  if (!text) return null
  const structured = typeof value === 'object' && value !== null
  return {
    label,
    value: text,
    long: opts.long ?? (structured || text.length > LONG || text.includes('\n')),
    mono: opts.mono ?? structured
  }
}

function fields(...items: (ApprovalField | null)[]): ApprovalField[] {
  return items.filter((f): f is ApprovalField => f !== null)
}

/** “quoted”, cut to *max* characters on a word. */
function quote(text: unknown, max = 60): string {
  const t = str(text).replace(/\s+/g, ' ').trim()
  if (!t) return ''
  const cut = t.length > max ? `${t.slice(0, max).replace(/\s+\S*$/, '')}…` : t
  return `“${cut}”`
}

function hostPath(url: unknown): string {
  const raw = str(url)
  try {
    const u = new URL(raw)
    return `${u.host}${u.pathname === '/' ? '' : u.pathname}`
  } catch {
    return raw
  }
}

/** "snake_case" or "camelCase" → "Snake case". */
function humanize(key: string): string {
  const words = key.replace(/([a-z])([A-Z])/g, '$1 $2').replace(/[_-]+/g, ' ').trim().toLowerCase()
  return words.charAt(0).toUpperCase() + words.slice(1)
}

// ── why it asks ──

// tools/browser.py: "The agent wants to act on <host>: it <risk>."
const BROWSER_WHY = /^The agent wants to act on (\S*): it (.+?)\.?$/
const GUARDRAILS = /^Guardrails:\s*/

function reasonOf(why: unknown): ApprovalReason | null {
  if (typeof why !== 'string' || !why.trim()) return null
  if (GUARDRAILS.test(why)) {
    const text = why.replace(GUARDRAILS, '')
    return { source: 'guardrails', text: text.charAt(0).toUpperCase() + text.slice(1) }
  }
  const m = BROWSER_WHY.exec(why.trim())
  if (m) {
    const risk = m[2]!
    const text = /payment-card/.test(risk)
      ? 'This sends payment-card details to the site.'
      : /password/.test(risk)
        ? 'This sends a password to the site.'
        : 'This may not be undoable.'
    return { source: 'browser', text }
  }
  return { source: 'other', text: why }
}

/** The browser's risky step, as an instruction: “Click “Submit order” on httpbin.org”. */
function browserSentence(input: Input): string | null {
  const m = typeof input.why === 'string' ? BROWSER_WHY.exec(input.why.trim()) : null
  if (!m) return null
  const host = m[1] ? ` on ${m[1]}` : ''
  const risk = m[2]!.replace(/, which may not be undoable$/, '')
  const click = /^clicks (.+)$/.exec(risk)
  if (click) return `Click ${click[1]!.replace(/^"(.*)"$/, '“$1”')}${host}`
  const submits = /^submits (.+)$/.exec(risk)
  if (submits) return `Submit ${submits[1]}${host}`
  return `${risk.charAt(0).toUpperCase()}${risk.slice(1)}${host}`
}

// ── per tool ──

type Summarizer = (input: Input, label: string) => Omit<ApprovalSummary, 'reason'>

const GITHUB: Record<string, (repo: string, input: Input) => string> = {
  create_issue: (repo, i) => `Open an issue in ${repo}: ${quote(i.title)}`,
  create_comment: (repo, i) => `Comment on ${repo}${i.issue_number ? ` #${str(i.issue_number)}` : ''}`,
  get_repo: repo => `Read ${repo}`,
  get_file: (repo, i) => `Read ${str(i.path) || 'a file'} in ${repo}`,
  list_issues: repo => `List the issues of ${repo}`,
  list_pulls: repo => `List the pull requests of ${repo}`,
  search_code: (_repo, i) => `Search code for ${quote(i.query)}`
}

const SUMMARIZERS: Record<string, Summarizer> = {
  email_send: i => ({
    sentence: `Email ${str(i.to) || 'someone'}${i.subject ? ` — ${quote(i.subject, 80)}` : ''}`,
    fields: fields(field('To', i.to), field('Subject', i.subject), field('Message', i.body, { long: true }))
  }),
  slack_notify: i => ({
    sentence: `Post to Slack: ${quote(i.message)}`,
    fields: fields(field('Message', i.message, { long: true }), field('Posting as', i.username))
  }),
  http_request: i => ({
    sentence: `${str(i.method).toUpperCase() || 'Call'} ${hostPath(i.url)}`,
    fields: fields(
      field('Method', str(i.method).toUpperCase()),
      field('URL', i.url, { mono: true }),
      field('Query', i.params),
      field('Headers', i.headers),
      field('Body', i.body, { long: true })
    )
  }),
  browser: (i) => {
    const action = str(i.action)
    const sentence = browserSentence(i)
      ?? ({
        navigate: `Open ${hostPath(i.url)}`,
        type: `Type into a field${i.submit ? ' and press Enter' : ''}`,
        select: `Choose ${quote(i.value)}`,
        press: `Press ${str(i.key) || 'a key'}`,
        click: 'Click an element on the page'
      } as Record<string, string>)[action]
      ?? `${humanize(action || 'act')} on the page`
    return {
      sentence,
      fields: fields(
        field('Action', humanize(action)),
        field('URL', i.url, { mono: true }),
        field('Text', i.text),
        field('Choice', i.value),
        field('Key', i.key)
      )
    }
  },
  file_create: i => ({
    sentence: `Create ${str(i.filename) || 'a file'}`,
    fields: fields(field('File', i.filename), field('Format', i.format), field('Content', i.content, { long: true }))
  }),
  github: (i) => {
    const repo = [str(i.owner), str(i.repo)].filter(Boolean).join('/') || 'GitHub'
    const op = str(i.operation)
    return {
      sentence: GITHUB[op]?.(repo, i) ?? `${humanize(op || 'call')} on ${repo}`,
      fields: fields(
        field('Repository', repo),
        field('Path', i.path),
        field('State', i.state),
        field('Title', i.title),
        field('Body', i.body, { long: true }),
        field('Search', i.query)
      )
    }
  },
  google_sheets: i => ({
    sentence: `${str(i.operation) === 'write' ? 'Write to' : 'Read'} ${str(i.range) || 'a range'} of a Google Sheet`,
    fields: fields(field('Sheet', i.spreadsheet_id, { mono: true }), field('Range', i.range), field('Values', i.values, { long: true }))
  }),
  s3_upload: i => ({
    sentence: `Upload ${str(i.filename) || 'content'} to S3`,
    fields: fields(field('File', i.filename), field('Type', i.content_type), field('Content', i.content, { long: true }))
  }),
  database_query: i => ({
    sentence: 'Run a database query',
    fields: fields(field('Query', i.query, { long: true, mono: true }))
  }),
  code_execute: i => ({
    sentence: `Run ${str(i.language) || 'code'}`,
    fields: fields(field('Code', i.code, { long: true, mono: true }))
  }),
  web_search: i => ({ sentence: `Search the web for ${quote(i.query)}`, fields: [] }),
  web_scrape: i => ({ sentence: `Read ${hostPath(i.url)}`, fields: fields(field('URL', i.url, { mono: true })) })
}

// Not shown as fields: the reason (said once, above) and the browser's element ref (internal).
const HIDDEN_KEYS = new Set(['why', 'ref'])
// What names a call best, when a tool says nothing of itself.
const TITLE_KEYS = /^(title|subject|name|summary|message|query|text)$/i

/** An MCP, custom or unknown tool: its name, then what it was given. */
function generic(input: Input, label: string): Omit<ApprovalSummary, 'reason'> {
  const all = Object.entries(input).filter(([k]) => !HIDDEN_KEYS.has(k))
  const text = all.filter(([, v]) => typeof v === 'string' && v.trim() && v !== REDACTED)
  const first = text.find(([k]) => TITLE_KEYS.test(k)) ?? text[0]
  return {
    sentence: first ? `${label}: ${quote(first[1])}` : label,
    fields: fields(...all.map(([k, v]) => field(humanize(k), v)))
  }
}

export function summarizeApproval(toolName: string, input: unknown, label: string = toolName): ApprovalSummary {
  const data: Input = input && typeof input === 'object' && !Array.isArray(input) ? input as Input : {}
  const summary = (SUMMARIZERS[toolName] ?? generic)(data, label)
  return { ...summary, reason: reasonOf(data.why) }
}
