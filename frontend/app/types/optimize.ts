export type OptimizationStatus = 'queued' | 'running' | 'ready' | 'applied' | 'discarded' | 'failed'
export type OptimizationPhase = 'queued' | 'collect' | 'baseline' | 'diagnose' | 'propose' | 'evaluate' | 'confirm' | 'done'

export interface OptimizePreview {
  can_start: boolean
  blockers: { code: string, message: string }[]
  warnings: string[]
  cases: {
    fix: number
    keep: number
    from_eval: number
    from_ratings: number
    items: { id: string, kind: 'fix' | 'keep', source: 'eval' | 'rating', task: string }[]
  }
  credits: { typical: number, max: number }
  balance: number
  models: { agent: string, judge: string, optimizer: string }
  dry_run_tools: string[]
  daily_limit: number
  used_today: number
}

export interface OptimizeCase {
  id: string
  kind: 'fix' | 'keep'
  source: 'eval' | 'rating'
  task: string
  reference?: string | null
  reason?: string | null
  comment?: string | null
  assertions?: { type: string, value?: string, criteria?: string }[] | null
  suite?: string | null
  run_id?: string | null
}

export interface CaseResult {
  passed: boolean | null
  score?: number
  detail?: string
  output?: string
  error?: string
  tools?: string[]
  dry_run?: string[]
  /** Set on cases whose outcome changed: did it hold on a second run? */
  confirmed?: boolean
}

export interface PromptEdit {
  op: 'replace' | 'remove' | 'add'
  old?: string | null
  after?: string | null
  new?: string | null
  why?: string
  causes?: number[]
  reason?: string
}

export interface OptimizeCandidate {
  strategy: string
  summary: string
  prompt: string
  edits: PromptEdit[]
  dropped: PromptEdit[]
  rejected?: string
  results?: Record<string, CaseResult>
  fixed?: number
  regressed?: number
  noise?: number
  score?: number
  errors?: number
}

export interface Optimization {
  id: string
  agent_id: string
  status: OptimizationStatus
  phase: OptimizationPhase | null
  progress: { done: number, total: number } | null
  summary: string | null
  error_message: string | null
  recommended: number | null
  base_version: number
  applied_version: number | null
  applied_candidate: number | null
  credits_used: number
  credits_reserved: number
  models: { agent: string | null, judge: string | null, optimizer: string | null }
  created_at: string
  started_at: string | null
  completed_at: string | null
  candidates_count: number
  // detail only
  base_prompt?: string
  diagnosis?: {
    causes: { title: string, explanation: string, cases: string[], hint: string }[]
    suggestions: { type: string, text: string }[]
  } | null
  cases?: OptimizeCase[]
  baseline?: Record<string, CaseResult> | null
  candidates?: OptimizeCandidate[] | null
}
