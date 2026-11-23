/**
 * An eval's results in words (docs/features/evals.md §4, sketch A): what a
 * case came to, and each check as a sentence — what it expected, what it
 * found — instead of the assertion's type name.
 */
import type { EvalAssertionResult, EvalCaseResultOut } from '~/types/eval'

/** right: answered, every check passed · wrong: answered, a check failed ·
 * unfinished: no answer to check (it errored or ran out of time). */
export type CaseOutcome = 'right' | 'wrong' | 'unfinished' | 'running' | 'waiting' | 'not_run'

export function caseOutcome(cr: Pick<EvalCaseResultOut, 'status' | 'passed'>): CaseOutcome {
  switch (cr.status) {
    case 'pending': return 'waiting'
    case 'running':
    case 'scoring': return 'running'
    case 'cancelled': return 'not_run'
    case 'error':
    case 'timeout': return 'unfinished'
    default: return cr.passed ? 'right' : 'wrong'
  }
}

export const OUTCOME_LABEL: Record<CaseOutcome, string> = {
  right: 'Right',
  wrong: 'Wrong',
  unfinished: 'Didn\'t finish',
  running: 'Running',
  waiting: 'Waiting',
  not_run: 'Not run'
}

/** A check as the case defined it (EvalCaseResultOut.case_def.assertions[i]). */
interface CheckDef { type?: string, value?: string, criteria?: string }

export interface CheckLine {
  /** What it expected, in words. */
  expects: string
  /** What it found ("found", "yes", "not found"…), or null when it wasn't run. */
  verdict: string | null
  passed: boolean | null
  /** The judge's reasons, or why a check couldn't be decided. */
  note: string | null
  /** Text the answer was expected to contain — highlighted in it. */
  mark: string | null
}

const quote = (s: string | undefined, n = 160) => {
  const t = (s ?? '').trim()
  return `“${t.length > n ? `${t.slice(0, n)}…` : t}”`
}

function expects(def: CheckDef): string {
  const v = def.value ?? ''
  switch (def.type) {
    case 'contains': return `Says ${quote(v)}`
    case 'not_contains': return `Doesn't say ${quote(v)}`
    case 'contains_text': return `Has ${quote(v)}`
    case 'not_contains_text': return `Doesn't have ${quote(v)}`
    case 'equals': return `Is exactly ${quote(v)}`
    case 'regex': return `Matches the pattern ${v}`
    case 'judge': return `A model judges: ${quote(def.criteria, 400)}`
    case 'faithfulness': return 'What it claims is backed by the sources it cites'
    case 'retrieves_source': return `Finds the document ${quote(v)}`
    case 'cites_source': return `Cites ${quote(v)}`
    default: return def.type ?? 'A check'
  }
}

function verdict(type: string | undefined, passed: boolean): string {
  if (type === 'judge' || type === 'faithfulness') return passed ? 'yes' : 'no'
  if (type?.startsWith('not_')) return passed ? 'it doesn\'t' : 'it does'
  if (type === 'equals' || type === 'regex') return passed ? 'it does' : 'it doesn\'t'
  if (type === 'retrieves_source') return passed ? 'found' : 'not found'
  if (type === 'cites_source') return passed ? 'cited' : 'not cited'
  return passed ? 'found' : 'not found'
}

/** The case's checks, each in words — the defined ones even when they weren't run. */
export function checkLines(cr: EvalCaseResultOut): CheckLine[] {
  const defs = (cr.case_def?.assertions ?? []) as CheckDef[]
  const results: (EvalAssertionResult | undefined)[] = cr.assertions ?? []
  const n = Math.max(defs.length, results.length)
  const lines: CheckLine[] = []
  for (let i = 0; i < n; i++) {
    const r = results[i]
    const def: CheckDef = defs[i] ?? { type: r?.type }
    const ran = r != null
    const deterministic = ['contains', 'contains_text'].includes(def.type ?? '')
    lines.push({
      expects: expects(def),
      verdict: ran ? verdict(def.type, r.passed) : null,
      passed: ran ? r.passed : null,
      note: ran && r.detail ? r.detail : null,
      mark: ran && r.passed && deterministic && def.value ? def.value : null
    })
  }
  return lines
}

/** The answer cut into plain and highlighted pieces (no HTML: rendered as text). */
export function markPieces(text: string, marks: string[]): { text: string, mark: boolean }[] {
  const wanted = [...new Set(marks.map(m => m.trim()).filter(m => m.length > 0))]
  if (!wanted.length || !text) return [{ text, mark: false }]
  const escaped = wanted.sort((a, b) => b.length - a.length).map(m => m.replace(/[.*+?^${}()|[\]\\]/g, '\\$&'))
  const re = new RegExp(`(${escaped.join('|')})`, 'gi')
  return text.split(re).filter(p => p !== '').map(p => ({ text: p, mark: wanted.some(w => w.toLowerCase() === p.toLowerCase()) }))
}
