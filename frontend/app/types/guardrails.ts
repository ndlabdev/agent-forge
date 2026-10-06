export type PiiType
  = | 'email' | 'phone' | 'credit_card' | 'national_id' | 'ssn' | 'iban' | 'ip_address' | 'secret'

export type PiiInputMode = 'off' | 'log' | 'hide' | 'block'
export type PiiOutputMode = 'off' | 'log' | 'mask' | 'block'
export type InjectionMode = 'off' | 'log' | 'warn' | 'block'
export type TermsMode = 'off' | 'log' | 'block'

export interface GuardrailsConfig {
  pii: { input: PiiInputMode, output: PiiOutputMode, types: PiiType[] }
  injection: { mode: InjectionMode, lock_actions: boolean }
  blocked_terms: { mode: TermsMode, terms: string[], apply_to: ('input' | 'output')[] }
}

/** What a guardrail found in a run — counts and kinds, never the matched text. */
export interface GuardrailEvent {
  check: 'pii' | 'injection' | 'blocked_terms'
  direction: 'input' | 'context' | 'output' | 'tool_result' | 'tool_call'
  action: 'logged' | 'hidden' | 'masked' | 'warned' | 'blocked' | 'approval'
  types?: Record<string, number>
  signals?: string[]
  tool?: string
  step?: number
}
