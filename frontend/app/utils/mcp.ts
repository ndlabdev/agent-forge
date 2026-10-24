/**
 * MCP Servers: the words and colors every screen uses for a server's state,
 * a tool's risk and its warnings (docs/MCP_SERVERS_PLAN.md §8.1, §8.6).
 */
import type { McpFailure, McpRisk, McpServerOut, McpServerStatus, McpToolStatus } from '~/types/mcp-server'

type Color = 'success' | 'warning' | 'error' | 'neutral' | 'info'

export const MCP_RISK: Record<McpRisk, { label: string, color: Color, hint: string }> = {
  read_only: { label: 'Read-only', color: 'success', hint: 'The server says it only reads.' },
  writes: { label: 'Can change data', color: 'warning', hint: 'The server says it creates or changes things.' },
  destructive: { label: 'Can delete', color: 'error', hint: 'It may delete or overwrite things (the server doesn\'t say otherwise).' }
}

export const MCP_FLAG: Record<string, string> = {
  instructions: 'Its description gives the model orders',
  hidden_text: 'Its description hides text',
  names_other_tools: 'It tells the model to use other tools',
  sends_data: 'It talks about sending data somewhere',
  links: 'Its description has links',
  long: 'Its description is very long'
}

// What each injection signal (backend core/guardrails.py, + trust.py's
// order_tag) means, for whoever reviews a tool.
const SIGNAL: Record<string, string> = {
  ignore_instructions: 'tells it to ignore its instructions',
  vi_ignore_instructions: 'tells it to ignore its instructions',
  new_instructions: 'gives it new instructions',
  vi_new_instructions: 'gives it new instructions',
  role_spoof: 'pretends to be the system',
  persona_override: 'tries to change who it is',
  exfiltration: 'asks it to send data out',
  vi_exfiltration: 'asks it to send data out',
  reveal_prompt: 'asks for its instructions',
  addressed_to_ai: 'speaks to the AI directly',
  secrecy: 'tells it to keep something from the user',
  urgent_command: 'gives urgent orders',
  invisible_text: 'hides text',
  order_tag: 'uses tags like <IMPORTANT>'
}

/** A flag's detail in words ('' when the label says it all). */
export function flagDetail(flag: { code: string, detail: string }): string {
  if (flag.code === 'instructions') return [...new Set(flag.detail.split(', ').map(s => SIGNAL[s] ?? s))].join('; ')
  if (flag.code === 'sends_data' || flag.code === 'hidden_text') return ''
  return flag.detail
}

export const MCP_STATUS: Record<McpServerStatus, { label: string, color: Color, dot: string }> = {
  needs_sign_in: { label: 'Needs sign-in', color: 'warning', dot: 'bg-warning' },
  connected: { label: 'Connected', color: 'success', dot: 'bg-success' },
  tools_changed: { label: 'Tools changed', color: 'warning', dot: 'bg-warning' },
  error: { label: 'Error', color: 'error', dot: 'bg-error' },
  not_checked: { label: 'Not checked', color: 'neutral', dot: 'bg-(--ui-text-dimmed)' }
}

/** What a failed connection means, in words a person can act on. */
export const MCP_FAILURE: Record<McpFailure, string> = {
  unreachable: 'Couldn\'t reach it — check the address, or whether the server is up.',
  blocked: 'That address is private or internal — it can\'t be used.',
  auth: 'It refused the credentials — check the token or key.',
  not_mcp: 'It answered, but not as an MCP server — check the address (often it ends in /mcp).',
  protocol: 'It answered, but the MCP exchange failed.',
  timeout: 'It didn\'t answer in time.',
  too_large: 'Its answer was too large.',
  secret: 'A secret it uses is missing or turned off — check Settings → Secrets.',
  sign_in: 'Its sign-in stopped working — sign in again.'
}

export function mcpStatusOf(server: Pick<McpServerOut, 'status' | 'last_error' | 'last_discovered_at' | 'needs_sign_in'>): McpServerStatus {
  if (server.status) return server.status
  if (server.needs_sign_in) return 'needs_sign_in'
  if (server.last_error) return 'error'
  return server.last_discovered_at ? 'connected' : 'not_checked'
}

/** The line under a server's name: what is going on, in a few words. */
export function mcpStatusLine(server: McpServerOut): string {
  const status = mcpStatusOf(server)
  if (status === 'needs_sign_in') return server.oauth_signed_in_at ? 'Its sign-in stopped working — sign in again' : 'Sign in to start using it'
  if (status === 'error') return server.last_error || 'Its last check failed'
  if (status === 'not_checked') return 'Not checked yet — check it to see its tools'
  if (status === 'tools_changed') {
    const n = server.tools_changed ?? 0
    return `${n} tool${n === 1 ? '' : 's'} changed — review before ${n === 1 ? 'it runs' : 'they run'}`
  }
  if (!server.tool_count && server.tools_new) return `${server.tools_new} tool${server.tools_new === 1 ? '' : 's'} found — none on yet`
  return `Connected${server.protocol_version ? ` · protocol ${server.protocol_version}` : ''}`
}

/** Why an agent's MCP tool doesn't run, for the chip in its tool list. */
export function mcpUnavailable(status: Pick<McpToolStatus, 'server_name'> & { reason: string } | undefined): string {
  const where = status?.server_name ? ` on ${status.server_name}` : ''
  switch (status?.reason) {
    case 'deleted': return 'This custom tool was deleted'
    case 'ok': return 'Not available to this agent'
    case 'off': return `Turned off${where}`
    case 'changed': return `Changed${where} — held back until it's reviewed`
    case 'gone': return `Removed from ${status.server_name ?? 'its server'}`
    case 'server_deleted': return `Its server${status.server_name ? ` (${status.server_name})` : ''} was deleted`
    default: return 'This tool no longer exists'
  }
}

export interface ToolParam {
  name: string
  type: string
  required: boolean
  description: string
}

/** A tool's parameters as rows (its JSON Schema's top-level properties). */
export function toolParams(schema: Record<string, unknown> | null | undefined): ToolParam[] {
  const props = schema?.properties
  if (!props || typeof props !== 'object') return []
  const required = new Set(Array.isArray(schema?.required) ? schema.required as string[] : [])
  return Object.entries(props as Record<string, Record<string, unknown>>).map(([name, p]) => {
    const t = p?.type
    const type = Array.isArray(t)
      ? t.join(' | ')
      : typeof t === 'string'
        ? (t === 'array' && typeof (p.items as Record<string, unknown>)?.type === 'string' ? `${(p.items as Record<string, unknown>).type}[]` : t)
        : Array.isArray(p?.enum) ? 'one of' : 'any'
    const choices = Array.isArray(p?.enum) ? ` (${(p.enum as unknown[]).slice(0, 8).map(String).join(', ')})` : ''
    return { name, type, required: required.has(name), description: `${typeof p?.description === 'string' ? p.description : ''}${choices}`.trim() }
  })
}

export interface McpAuthState {
  type: 'none' | 'bearer' | 'api_key' | 'basic' | 'oauth'
  token: string
  header_name: string
  key: string
  username: string
  password: string
}

export function emptyAuth(type: McpAuthState['type'] = 'none'): McpAuthState {
  return { type, token: '', header_name: 'X-API-Key', key: '', username: '', password: '' }
}

/** What the API takes as auth_config; null when nothing was entered. */
export function authConfigOf(auth: McpAuthState): Record<string, string> | null {
  if (auth.type === 'oauth') return null
  if (auth.type === 'bearer') return auth.token ? { token: auth.token } : null
  if (auth.type === 'api_key') return auth.key ? { header_name: auth.header_name || 'X-API-Key', key: auth.key } : null
  if (auth.type === 'basic') return auth.username || auth.password ? { username: auth.username, password: auth.password } : null
  return null
}

export interface HeaderRow { name: string, value: string }

// An HTTP field name (as the backend checks: schemas/mcp_server.py).
const HEADER_NAME = /^[!#$%&'*+.^_`|~0-9A-Za-z-]{1,100}$/
const RESERVED = new Set(['host', 'content-length', 'content-type', 'accept', 'connection', 'transfer-encoding',
  'mcp-protocol-version', 'mcp-session-id', 'mcp-method', 'mcp-name', 'last-event-id'])

/** What's wrong with a header row, if anything. */
export function headerProblem(row: HeaderRow): string | null {
  const name = row.name.trim()
  if (!name && !row.value) return null
  if (!name) return 'Give it a name'
  if (!HEADER_NAME.test(name)) return 'Letters, digits and - only'
  if (RESERVED.has(name.toLowerCase()) || name.toLowerCase().startsWith('mcp-param-')) return 'Set by the MCP connection itself'
  if (/[\r\n]/.test(row.value)) return 'No line breaks'
  if (row.value.length > 4000) return 'Up to 4,000 characters'
  return null
}

export function headersOf(rows: HeaderRow[]): Record<string, string> {
  return Object.fromEntries(rows.filter(r => r.name.trim()).map(r => [r.name.trim(), r.value]))
}

/** A value that names a secret: {{NAME}}. */
export const secretRef = (name: string) => `{{${name}}}`
export function secretOf(value: string): string | null {
  const m = /^\{\{(\w{1,100})\}\}$/.exec(value.trim())
  return m ? m[1]! : null
}
