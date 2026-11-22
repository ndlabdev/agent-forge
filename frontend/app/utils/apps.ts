/**
 * The Apps page (docs/CONNECTIONS_PLAN.md): the words for an app's category,
 * and how a newly connected app's tools are first set — reads on, the rest
 * asking first, deletions and tools with warnings off. The person sees the
 * list and saves it; nothing is turned on behind their back.
 */
import type { AppCategory, McpServerToolOut } from '~/types/mcp-server'

export const APP_CATEGORIES: Record<AppCategory, string> = {
  crm: 'CRM',
  helpdesk: 'Helpdesk',
  chat: 'Chat',
  projects: 'Projects',
  docs: 'Docs',
  dev: 'Dev',
  payments: 'Payments'
}

/** What a tool starts as on the list after connecting. */
export function suggestedChoice(tool: McpServerToolOut): { on: boolean, ask_before: boolean } {
  if (tool.state === 'approved') return { on: tool.is_enabled, ask_before: tool.ask_before ?? true }
  if (tool.flags?.length) return { on: false, ask_before: true }
  if (tool.risk === 'read_only') return { on: true, ask_before: false }
  // Says it deletes: off. Says nothing either way: on, asking every time.
  if (tool.annotations?.destructiveHint === true) return { on: false, ask_before: true }
  return { on: true, ask_before: true }
}

/** A tool's risk as the app declares it — null when it says nothing either
 * way (the MCP default reads as "may delete", which alarms more than it informs). */
export function declaredRisk(tool: McpServerToolOut): McpServerToolOut['risk'] | null {
  const a = tool.annotations ?? {}
  return 'readOnlyHint' in a || 'destructiveHint' in a ? (tool.risk ?? null) : null
}

/** Where to go back to after connecting from somewhere else (an agent, a Gallery listing). */
const RETURN_KEY = 'apps:return'

export function rememberReturn(path: string | null) {
  try {
    if (path && path.startsWith('/') && !path.startsWith('//')) sessionStorage.setItem(RETURN_KEY, path)
    else sessionStorage.removeItem(RETURN_KEY)
  } catch { /* private mode: no way back offered */ }
}

/** Where to go back to, if connecting started elsewhere (kept until left). */
export function peekReturn(): string | null {
  try {
    const path = sessionStorage.getItem(RETURN_KEY)
    return path && path.startsWith('/') && !path.startsWith('//') ? path : null
  } catch {
    return null
  }
}

/** Apps people ask for that can't be connected yet, and why (docs/CONNECTIONS_PLAN.md §2). */
export const COMING_LATER: { name: string, icon: string, why: string }[] = [
  { name: 'Gmail & Google Calendar', icon: 'i-simple-icons-gmail', why: 'Google\'s own connection is still a preview. Until then, forward mail to an agent\'s inbox.' },
  { name: 'Outlook', icon: 'i-lucide-mail', why: 'Microsoft has no official connection for agents yet.' },
  { name: 'Zendesk', icon: 'i-simple-icons-zendesk', why: 'Zendesk hasn\'t published one yet.' }
]
