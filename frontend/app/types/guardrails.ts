export type PiiType
  = | 'email' | 'phone' | 'credit_card' | 'national_id' | 'ssn' | 'iban' | 'ip_address' | 'secret'

export type PiiInputMode = 'off' | 'log' | 'hide' | 'block'
export type PiiOutputMode = 'off' | 'log' | 'mask' | 'block'
export type InjectionMode = 'off' | 'log' | 'warn' | 'block'
export type TermsMode = 'off' | 'log' | 'block'

export interface GuardrailsConfig {
  pii: { input: PiiInputMode, output: PiiOutputMode, types: PiiType[] }
  injection: { mode: InjectionMode, lock_actions: boolean, detector: 'patterns' | 'model' }
  blocked_terms: { mode: TermsMode, terms: string[], apply_to: ('input' | 'output')[] }
  /** What it may do (docs/GUARDRAILS_PLAN.md G2). Empty lists: anywhere. */
  actions: { rule_of_two: boolean, email_to: string[], web_hosts: string[] }
  /** The answer (G5): harmful content checked by a model; kept to its topics. */
  output: { moderation: 'off' | 'log' | 'block', topics: string }
}

/** Which of the rule of two's three the agent has, and through what. */
export interface AgentRiskProfile {
  reads_outside: string[]
  private_data: string[]
  acts: string[]
  all_three: boolean
  rule_of_two: boolean
  /** Its organization's minimum, when it set one. */
  org_floor: GuardrailsConfig | null
}

export interface OrgGuardrails {
  floor: GuardrailsConfig | null
  can_edit: boolean
}

/** What a guardrail found in a run — counts and kinds, never the matched text. */
export interface GuardrailEvent {
  check: 'pii' | 'injection' | 'blocked_terms' | 'rule_of_two' | 'destination' | 'prompt_leak' | 'moderation' | 'topics'
  direction: 'input' | 'attachment' | 'context' | 'output' | 'tool_result' | 'tool_call'
  action: 'logged' | 'hidden' | 'masked' | 'warned' | 'blocked' | 'approval' | 'refused'
  types?: Record<string, number>
  signals?: string[]
  tool?: string
  step?: number
}
