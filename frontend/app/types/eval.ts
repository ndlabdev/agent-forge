export type AssertionType = 'contains' | 'not_contains' | 'contains_text' | 'not_contains_text' | 'equals' | 'regex' | 'judge'
  | 'retrieves_source' | 'cites_source' | 'faithfulness'

export interface Assertion {
  type: AssertionType
  value?: string
  criteria?: string
}

export interface EvalCaseDef {
  input: string
  assertions: Assertion[]
  /** Run the case as Deep Research (the output is the report). */
  research?: { depth: 'quick' | 'standard' } | null
}

export interface EvalSuiteOut {
  id: string
  agent_id: string
  name: string
  description: string | null
  cases: EvalCaseDef[]
  created_at: string
  updated_at: string
}

export interface EvalSuiteCreate {
  name: string
  description?: string | null
  cases: EvalCaseDef[]
}

/** partial: ended before every case ran (out of time, or interrupted) — totals cover the cases that ran. */
export type EvalStatus = 'draft' | 'running' | 'completed' | 'failed' | 'cancelled' | 'partial'

export interface EvalRunOut {
  id: string
  suite_id: string
  agent_id: string
  status: EvalStatus
  baseline_run_id: string | null
  total_cases: number
  completed_cases: number
  passed: number
  failed: number
  avg_score: number | null
  total_cost: number | null
  total_credits_used: number
  /** Model-judged checks the platform paid for (billed when it ends). */
  judge_calls?: number
  /** What was tested: the agent's version and the suite's revision. */
  agent_version?: number | null
  suite_revision?: number | null
  /** Each case run this many times; cases whose runs disagree are flaky. */
  repeats?: number
  flaky?: number
  error_message: string | null
  started_at: string | null
  completed_at: string | null
  created_at: string
}

export interface EvalAssertionResult {
  type: string
  passed: boolean
  score?: number
  detail?: string
}

export interface EvalCaseResultOut {
  id: string
  case_index: number
  run_id: string | null
  input: string
  output: string | null
  passed: boolean
  score: number | null
  judge_reasoning: string | null
  assertions: EvalAssertionResult[] | null
  status: string | null
  total_cost: number | null
  duration_ms: number | null
  created_at: string
}

export interface EvalRunDetailOut extends EvalRunOut {
  case_results: EvalCaseResultOut[]
  regressions: Record<number, 'regressed' | 'fixed' | 'same' | 'flaky'>
  /** The eval it was compared with. */
  baseline?: { id: string, agent_version: number | null, suite_revision: number | null, created_at: string } | null
}
