import type { AlertIncidentOut, AlertMetric, AlertOperator, AlertRuleOut, RemindMinutes } from '~/types/alert'
import type { RunReason } from '~/types/analytics'
import { RUN_REASON } from '~/utils/runs'

/** The kinds of rule, as the New rule page offers them (docs/ALERTS_PLAN.md,
 * the shared form): each a metric and how its sentence starts. */
export interface AlertKind {
  id: string
  title: string
  hint: string
  metric: AlertMetric
  operator: AlertOperator
  threshold: number
  window: number
  icon: string
}

export const ALERT_KINDS: AlertKind[] = [
  { id: 'streak', title: 'Fails runs in a row', hint: 'Some runs in a row end in an error or time out', metric: 'consecutive_failures', operator: 'gte', threshold: 3, window: 60, icon: 'i-lucide-repeat' },
  { id: 'rate', title: 'Too many runs fail', hint: 'More than a share of its runs fail, out of 5 or more', metric: 'error_rate', operator: 'gt', threshold: 20, window: 60, icon: 'i-lucide-percent' },
  { id: 'slow', title: 'Runs get slow', hint: 'Runs take longer than you expect on average', metric: 'avg_duration', operator: 'gt', threshold: 30_000, window: 120, icon: 'i-lucide-timer' },
  { id: 'spend', title: 'Spends too many credits', hint: 'More credits in a day than you set', metric: 'credits_per_day', operator: 'gt', threshold: 500, window: 1440, icon: 'i-lucide-coins' },
  { id: 'quiet', title: 'Stops running', hint: 'No run at all for some hours', metric: 'run_count', operator: 'lt', threshold: 1, window: 1440, icon: 'i-lucide-moon' },
  { id: 'busy', title: 'Runs too often', hint: 'More runs within a while than you expect', metric: 'run_count', operator: 'gt', threshold: 50, window: 60, icon: 'i-lucide-activity' },
  { id: 'guard', title: 'Guardrails flag runs', hint: 'A likely prompt injection, a prompt leak, a refused destination — or anything blocked', metric: 'guardrail_flags', operator: 'gte', threshold: 1, window: 60, icon: 'i-lucide-shield-alert' }
]

export function kindOf(rule: Pick<AlertRuleOut, 'metric' | 'operator' | 'threshold'>): AlertKind {
  if (rule.metric === 'run_count') {
    const quiet = (rule.operator === 'lt' || rule.operator === 'lte')
    return ALERT_KINDS.find(k => k.id === (quiet ? 'quiet' : 'busy'))!
  }
  if (rule.metric === 'cost_per_day') return { ...ALERT_KINDS.find(k => k.id === 'spend')!, metric: 'cost_per_day', title: 'Costs too much (provider $)' }
  return ALERT_KINDS.find(k => k.metric === rule.metric) ?? ALERT_KINDS[0]!
}

export const WINDOW_OPTIONS = [
  { label: '15 minutes', value: 15 }, { label: '30 minutes', value: 30 }, { label: 'hour', value: 60 },
  { label: '2 hours', value: 120 }, { label: '6 hours', value: 360 }, { label: 'day', value: 1440 },
  { label: '3 days', value: 4320 }, { label: 'week', value: 10080 }
]

export const REMIND_OPTIONS: { label: string, value: RemindMinutes }[] = [
  { label: 'once a day', value: 1440 }, { label: 'every 6 hours', value: 360 },
  { label: 'every hour', value: 60 }, { label: 'never', value: 0 }
]

export function windowText(minutes: number): string {
  if (minutes % 1440 === 0) return minutes === 1440 ? 'a day' : `${minutes / 1440} days`
  if (minutes % 60 === 0) return minutes === 60 ? 'an hour' : `${minutes / 60} hours`
  return `${minutes} min`
}

const OP_WORDS: Record<AlertOperator, string> = { gt: 'more than', gte: 'at least', lt: 'fewer than', lte: 'at most' }

function seconds(ms: number): string {
  return ms >= 60_000 ? `${+(ms / 60_000).toFixed(1)} min` : `${+(ms / 1000).toFixed(1)} s`
}

/** A rule as a sentence: "Price Checker: more than 10% of runs fail within 30 min". */
export function ruleSentence(rule: Pick<AlertRuleOut, 'metric' | 'operator' | 'threshold' | 'window_minutes' | 'agent_name' | 'agent_id'>): string {
  const who = rule.agent_id ? (rule.agent_name || 'Its agent') : 'Any agent'
  const op = OP_WORDS[rule.operator]
  const t = rule.threshold
  const win = windowText(rule.window_minutes)
  switch (rule.metric) {
    case 'consecutive_failures':
      return `${who} fails ${t} run${t === 1 ? '' : 's'} in a row`
    case 'error_rate':
      return `${who}: ${op} ${t}% of runs fail within ${win}`
    case 'avg_duration':
      return `${who}: runs take ${op} ${seconds(t)} on average, over ${win}`
    case 'credits_per_day':
      return `${who} spends ${op} ${formatNumber(t)} credits in a day`
    case 'cost_per_day':
      return `${who}: provider cost ${op} $${t} in a day`
    case 'run_count':
      if ((rule.operator === 'lt' && t === 1) || (rule.operator === 'lte' && t === 0)) return `${who} doesn't run for ${win}`
      return `${who}: ${op} ${t} runs within ${win}`
    case 'guardrail_flags':
      return `${who}: guardrails flag ${op} ${t} run${t === 1 ? '' : 's'} within ${win}`
  }
}

/** A measured value in the rule's own units. */
export function valueText(metric: AlertMetric, value: number): string {
  if (metric === 'error_rate') return `${Math.round(value)}%`
  if (metric === 'avg_duration') return seconds(value)
  if (metric === 'cost_per_day') return `$${value.toFixed(2)}`
  return formatNumber(Math.round(value))
}

/** Where a rule's number stands now, in its own words ("2 failed in a row now"). */
export function nowText(rule: Pick<AlertRuleOut, 'metric' | 'operator' | 'agent_id'>, value: number): string {
  const v = valueText(rule.metric, value)
  const most = rule.agent_id ? '' : 'at most '
  switch (rule.metric) {
    case 'consecutive_failures': return value ? `${most}${v} failed in a row now` : 'no failure in a row now'
    case 'error_rate': return `${most}${v} failing now`
    case 'avg_duration': return `${most}${v} on average now`
    case 'credits_per_day': return `${most}${v} credits today`
    case 'cost_per_day': return `${most}${v} today`
    case 'run_count': return `${v} run${value === 1 ? '' : 's'} in its window`
    case 'guardrail_flags': return `${most}${v} flagged in its window`
  }
}

export function reasonLabel(code: string): string {
  return RUN_REASON[code as RunReason]?.label ?? code
}

export function shortDate(iso: string): string {
  return new Date(iso).toLocaleDateString('en-US', { month: 'short', day: 'numeric' })
}

export function daysSince(iso: string, now = new Date()): number {
  return Math.max(0, Math.floor((now.getTime() - new Date(iso).getTime()) / 86_400_000))
}

/** A moment, short: "Oct 27, 2:09 PM". */
export function shortWhen(iso: string): string {
  return new Date(iso).toLocaleString('en-US', { month: 'short', day: 'numeric', hour: 'numeric', minute: '2-digit' })
}

/** "Failing since Mar 3 · 238 days" / "No run since Oct 20 · 7 days" /
 * "Open since 2:14 PM · 3 h" — when an open incident began (a streak: when
 * the failures began; an agent that stopped running: its last run). */
export function openSince(inc: AlertIncidentOut, now = new Date()): string {
  const stopped = inc.metric === 'run_count' && (inc.operator === 'lt' || inc.operator === 'lte') && inc.context.last_run_at
  const since = stopped ? inc.context.last_run_at! : inc.context.failing_since || inc.started_at
  const days = daysSince(since, now)
  const word = stopped ? 'No run since' : inc.context.failing_since ? 'Failing since' : 'Open since'
  if (days >= 1) return `${word} ${shortDate(since)} · ${days} day${days === 1 ? '' : 's'}`
  const hours = Math.floor((now.getTime() - new Date(since).getTime()) / 3_600_000)
  return `${word} ${new Date(since).toLocaleTimeString('en-US', { hour: 'numeric', minute: '2-digit' })}${hours ? ` · ${hours} h` : ''}`
}

/** How long an ended incident lasted. */
export function lasted(inc: Pick<AlertIncidentOut, 'started_at' | 'ended_at'>): string {
  if (!inc.ended_at) return ''
  const mins = Math.max(1, Math.round((new Date(inc.ended_at).getTime() - new Date(inc.started_at).getTime()) / 60_000))
  if (mins < 60) return `${mins} min`
  if (mins < 2880) return `${Math.round(mins / 60)} h`
  return `${Math.round(mins / 1440)} days`
}

/** The failed runs behind an incident, on the Runs page. */
export function failedRunsLink(agentId: string | null): string {
  return agentId ? `/runs?agent=${agentId}&status=failed` : '/runs?status=failed'
}

/** What happens when it holds: "First told you Mar 13 by email and in the app;
 * then once a day while it lasts; you'll hear when it's back to normal." */
export function tellingText(rule: Pick<AlertRuleOut, 'channel_in_app' | 'channel_email' | 'remind_minutes' | 'notify_resolved'>): string {
  const how = [rule.channel_in_app && 'in the app', rule.channel_email && 'by email'].filter(Boolean).join(' and ') || 'nowhere (no channel on)'
  const remind = REMIND_OPTIONS.find(o => o.value === rule.remind_minutes)?.label ?? 'never'
  return `Tells you ${how}; reminds ${remind === 'never' ? 'never' : remind} while it lasts${rule.notify_resolved ? '; says when it\'s over' : ''}.`
}

export type StateChip = { label: string, color: 'error' | 'success' | 'neutral' | 'warning' }

/** Where a rule stands, in a word or two. */
export function ruleChip(rule: AlertRuleOut, now = new Date()): StateChip {
  if (!rule.is_active) return { label: 'Off', color: 'neutral' }
  if (rule.muted_until && new Date(rule.muted_until) > now) {
    return { label: `Snoozed until ${new Date(rule.muted_until).toLocaleString('en-US', { month: 'short', day: 'numeric', hour: 'numeric', minute: '2-digit' })}`, color: 'warning' }
  }
  if (rule.state === 'firing') return { label: rule.open_incidents > 1 ? `Firing · ${rule.open_incidents} agents` : 'Firing', color: 'error' }
  if (rule.state === 'ok') return { label: rule.last_value != null ? `OK · ${nowText(rule, rule.last_value)}` : 'OK', color: 'success' }
  if (rule.last_run_at && daysSince(rule.last_run_at, now) >= 2) return { label: `No runs since ${shortDate(rule.last_run_at)}`, color: 'neutral' }
  if (!rule.last_run_at) return { label: 'No runs yet', color: 'neutral' }
  return { label: rule.last_checked_at ? 'Nothing to measure now' : 'Not checked yet', color: 'neutral' }
}
