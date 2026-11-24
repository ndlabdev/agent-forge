/**
 * Runs: where a run came from and the way back there, whether it can be run
 * again, what to do about an error, and the list's filters in the URL
 * (docs/RUNS_UI_PLAN.md §3).
 */
import type { RunReason } from '~/types/analytics'
import type { RunFilters, RunGroup, RunOut, RunSource } from '~/types/run'

export const RUN_SOURCE: Record<RunSource, { label: string, icon: string }> = {
  manual: { label: 'Started here', icon: 'i-lucide-play' },
  chat: { label: 'Chat', icon: 'i-lucide-message-square' },
  schedule: { label: 'Schedule', icon: 'i-lucide-calendar-clock' },
  batch: { label: 'Batch', icon: 'i-lucide-layers' },
  step: { label: 'Step', icon: 'i-lucide-corner-down-right' },
  widget: { label: 'Website widget', icon: 'i-lucide-globe' },
  webhook: { label: 'Webhook', icon: 'i-lucide-webhook' },
  api: { label: 'API (MCP / A2A)', icon: 'i-lucide-plug' },
  eval: { label: 'Eval', icon: 'i-lucide-clipboard-check' }
}

/** The Source filter: every source but eval (an eval's cases are in its tab). */
export const SOURCE_FILTERS = (Object.keys(RUN_SOURCE) as RunSource[])
  .filter(s => s !== 'eval')
  .map(s => ({ label: RUN_SOURCE[s].label, value: s, icon: RUN_SOURCE[s].icon }))

type RunRef = Pick<RunOut, 'agent_id' | 'source' | 'session_id' | 'schedule_id' | 'batch_id' | 'parent_run_id'>

/** Where it started, as a link back there — or null (started here, or nowhere to go). */
export function runOrigin(run: RunRef): { text: string, to: string } | null {
  switch (run.source) {
    case 'chat':
      return run.session_id
        ? { text: 'from a conversation', to: `/agents/${run.agent_id}?session=${run.session_id}#chat` }
        : null
    case 'step':
      return run.parent_run_id ? { text: 'made by another run', to: `/runs/${run.parent_run_id}` } : null
    case 'schedule':
      return run.schedule_id ? { text: 'by a schedule', to: `/agents/${run.agent_id}#schedules` } : null
    case 'batch':
      return run.batch_id ? { text: 'from a batch', to: `/agents/${run.agent_id}#batch` } : null
    case 'widget':
      return { text: 'asked on your website', to: `/agents/${run.agent_id}#widget` }
    case 'webhook':
      return { text: 'by the agent\'s trigger URL', to: `/agents/${run.agent_id}#webhooks` }
    case 'api':
      return { text: 'by an MCP client or another agent', to: `/agents/${run.agent_id}#connect` }
    case 'eval':
      return { text: 'a case of an eval', to: `/agents/${run.agent_id}#evals` }
    default:
      return null
  }
}

/** Only a run that stands on its own, failed, and yours (backend runs.rerun). */
export function canRunAgain(run: Pick<RunOut, 'status' | 'source' | 'parent_run_id' | 'origin'> & { run_by?: string | null }): boolean {
  if (run.run_by) return false
  if (run.status !== 'error' && run.status !== 'timeout') return false
  if (run.parent_run_id || run.origin === 'eval' || run.origin === 'widget') return false
  return !run.source || run.source === 'manual' || run.source === 'schedule' || run.source === 'batch'
    || run.source === 'webhook' || run.source === 'api'
}

/** What to do about a failed run, from its error. */
export function errorNext(run: Pick<RunOut, 'status' | 'error_message' | 'agent_id'> & { missing_tools?: string[] | null }):
{ hint: string, action?: { label: string, to: string } } | null {
  const msg = (run.error_message ?? '').toLowerCase()
  if (run.status === 'timeout' || msg.includes('time limit') || msg.includes('timed out')) {
    return { hint: 'It ran out of time. A shorter task, fewer steps or a faster model helps; your plan sets the limit.', action: { label: 'Plans', to: '/settings/billing' } }
  }
  if (msg.includes('quota') || msg.includes('rate limit')) {
    return { hint: 'The AI provider refused for now — nothing is wrong with the agent. Try again later, or use your own provider key.', action: { label: 'Provider keys', to: '/settings/api-keys' } }
  }
  if (msg.includes('rejected the request')) {
    return { hint: 'The model refused part of the request — often an image, a file or a tool it doesn\'t support. Another model may take it.', action: { label: 'Its model', to: `/agents/${run.agent_id}#config` } }
  }
  if (msg.includes('credit')) {
    return { hint: 'Not enough credits.', action: { label: 'Credits', to: '/settings/billing' } }
  }
  if (run.missing_tools?.length) {
    return { hint: 'Some of its tools couldn\'t be used.', action: { label: 'Its tools', to: `/agents/${run.agent_id}#config` } }
  }
  return null
}

/** Why a run failed (backend core/run_reasons): Analytics' "Why runs failed"
 * and the Runs page's reason filter. */
export const RUN_REASON: Record<RunReason, { label: string, hint: string }> = {
  time_limit: { label: 'Ran out of time', hint: 'A shorter task, fewer steps or a faster model; your plan sets the limit' },
  provider_quota: { label: 'AI provider quota used up', hint: 'Not the agent — the provider account; or use your own key' },
  provider_busy: { label: 'AI provider busy', hint: 'Not the agent — overloaded or rate-limited; try again later' },
  model_rejected: { label: 'Model rejected the request', hint: 'Often an image, file or tool it doesn\'t support' },
  out_of_credits: { label: 'Out of credits', hint: 'Add credits to keep it running' },
  step_limit: { label: 'Hit its step limit', hint: 'Raise its max steps, or make the task smaller' },
  tools_unavailable: { label: 'Tools unavailable', hint: 'A tool it uses couldn\'t be reached' },
  other: { label: 'Other', hint: 'Open the runs to read their errors' }
}

// ── Filters in the URL ───────────────────────────────────────
const KEYS = ['q', 'source', 'status', 'agent', 'model', 'schedule', 'from', 'to', 'reason', 'days', 'batch', 'session'] as const
const TIME = 'time'

type Query = Record<string, string | null | (string | null)[] | undefined>

export function filtersFromQuery(query: Query): RunFilters {
  const one = (k: string) => {
    const v = query[k]
    const s = Array.isArray(v) ? v[0] : v
    return s ? String(s).slice(0, 200) : undefined
  }
  const f: RunFilters = {}
  for (const k of KEYS) {
    const v = one(k)
    if (v) (f as Record<string, string>)[k] = v
  }
  const t = one(TIME)
  if (t) f.datePreset = t
  if (one('everyone') === '1') f.everyone = true
  if (one('view') === 'all') f.view = 'all'
  if (f.source && !SOURCE_FILTERS.some(s => s.value === f.source)) delete f.source
  const day = /^\d{4}-\d{2}-\d{2}$/
  if (!(f.from && day.test(f.from) && f.to && day.test(f.to))) {
    delete f.from
    delete f.to
  }
  if (f.days !== 'local' || !f.from) delete f.days
  if (f.reason && !(f.reason in RUN_REASON)) delete f.reason
  return f
}

export function filtersToQuery(f: RunFilters): Record<string, string> {
  const q: Record<string, string> = {}
  for (const k of KEYS) {
    const v = f[k]
    if (typeof v === 'string' && v.trim()) q[k] = v.trim()
  }
  if (f.datePreset) q[TIME] = f.datePreset
  if (f.everyone) q.everyone = '1'
  if (f.view) q.view = f.view
  return q
}

/** "Oct 25, 15:30" in the viewer's own clock and words; the year when it isn't this one. */
export function runTime(iso: string | null | undefined, now = new Date()): string {
  if (!iso) return '—'
  const d = new Date(iso)
  if (Number.isNaN(d.getTime())) return '—'
  return d.toLocaleString(undefined, {
    month: 'short', day: 'numeric', hour: '2-digit', minute: '2-digit',
    ...(d.getFullYear() !== now.getFullYear() ? { year: 'numeric' } : {})
  })
}

/** One line per piece of work suits a look at what happened; a filter on a
 * run's own details (status, source, model, time, a schedule…) wants every run. */
export function groupedView(f: RunFilters): boolean {
  return f.view !== 'all' && !(f.status || f.source || f.model || f.datePreset || f.from || f.reason || f.schedule
    || f.batch || f.session || f.everyone)
}

/** Where a line of the runs page leads. */
export function groupLink(g: Pick<RunGroup, 'kind' | 'ref' | 'agent_id' | 'run_id'>): string {
  switch (g.kind) {
    case 'list': return `/agents/${g.agent_id}?batch=${g.ref}#batch`
    case 'chat': return `/agents/${g.agent_id}?session=${g.ref}#chat`
    case 'schedule': return `/runs?schedule=${g.ref}&view=all`
    default: return `/runs/${g.run_id ?? g.ref}`
  }
}
