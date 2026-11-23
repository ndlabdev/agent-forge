import type { ApprovalConfig } from '~/types/approval'
import type { CollaborationConfig } from '~/types/collaboration'
import type { GuardrailsConfig } from '~/types/guardrails'

/** The subset of JSON Schema an output schema may use (checked by the API). */
export type JsonSchema = Record<string, unknown>

export interface AgentOut {
  id: string
  org_id: string | null
  /** The plan its Pro features go by for you (its organization's, else yours); from GET /agents/{id}. */
  plan?: 'free' | 'pro' | 'business' | null
  /** Your access to it (GET /agents/{id}, the list): use · automate · manage. */
  access?: 'use' | 'automate' | 'manage' | null
  /** Where it comes from (GET /agents/{id}): 'owner' (yours), 'role' (owner / admin
   *  of its organization: access_role), 'share' (shared_by whom, shared_at when). */
  access_via?: 'owner' | 'role' | 'share' | null
  access_role?: string | null
  shared_by?: string | null
  shared_at?: string | null
  /** A multi-step agent: its steps (each agent step with its agent's name). */
  pipeline?: import('~/types/pipeline').PipelineStepDef[] | null
  name: string
  description: string | null
  system_prompt: string
  model_preference: string
  tools: string[]
  approval_config: ApprovalConfig | null
  collaboration_config: CollaborationConfig | null
  max_steps: number
  max_budget: number
  is_public: boolean
  clone_count: number
  version: number
  total_runs: number
  success_rate: number
  /** When a run of it last finished. */
  last_run_at?: string | null
  /** List only: its failed runs in the last 7 days. */
  recent_failed?: number
  prompt_template_id: string | null
  prompt_version_pinned: number | null
  prompt_template_values: Record<string, string> | null
  /** Structured output: JSON Schema the final answer must match (null = plain text). */
  output_schema: JsonSchema | null
  guardrails: GuardrailsConfig | null
  /** Memory: use the owner's notes on every run. */
  memory_notes: boolean
  memory_people: boolean
  created_at: string
  updated_at: string
}

export interface AgentFilters {
  search?: string
  model?: string
  tool?: string
  /** Only one space's agents: 'personal', or an organization's id. */
  space?: string
  /** newest (the API's default), recent (last run, else created), name, runs. */
  sort?: 'newest' | 'recent' | 'name' | 'runs'
}

/** An agent in the trash (GET /agents/deleted — docs/AGENTS_UI_PLAN.md §7). */
export interface DeletedAgent {
  id: string
  name: string
  description: string | null
  org_id: string | null
  steps: number
  model_preference: string
  deleted_at: string
  /** "you", someone's name, or null. */
  deleted_by: string | null
  restorable_until: string
  schedules_paused: number
  total_runs: number
}

/** GET /agents/{id}/overview — for its managers. */
/** GET /agents/{id}/quality — its tests by version, and real use by month. */
export interface AgentQuality {
  version: number
  months: { month: string, runs: number, finished: number, failed: number, rated_up: number, rated_down: number }[]
  versions_saved: { version: number, at: string }[]
  totals: { runs: number, finished: number, failed: number, rated_up: number, rated_down: number }
  good_answers: number
  rated_down: { run_id: string, task: string, at: string }[]
  tests: {
    suite_id: string
    name: string
    versions: { version: number | null, passed: number, total: number, flaky: number, eval_run_id: string, at: string }[]
  }[]
  /** Suites with no result yet (made, not run). */
  suites_not_run: string[]
}

export interface AgentOverview {
  instructions: { from_library: { id: string, name: string | null, missing: boolean } | null }
  model_preference: string
  tools: number
  steps: number
  knowledge_bases: number
  schedules: { active: number, paused: number }
  webhooks: number
  widget_on: boolean
  members: number
  published: boolean
  step_of: { id: string, name: string }[]
  runs_7d: { total: number, failed: number }
  last_run_at: string | null
  recent_errors: { run_id: string, at: string, message: string }[]
  last_eval: { suite: string, status: string, passed: number, failed: number, total: number, at: string } | null
}

/** GET /agents/{id} of an agent in the trash, for whoever may restore it (410). */
export interface DeletedAgentGone {
  code: 'AGENT_DELETED'
  name: string
  deleted_at: string
  deleted_by: string | null
  restorable_until: string
}

export interface AgentUpdate {
  /** Replaces the steps of a multi-step agent. */
  /** The steps as the API takes them (the server numbers them). */
  pipeline?: Record<string, unknown>[]
  name?: string
  description?: string | null
  system_prompt?: string
  model_preference?: string
  tools?: string[]
  max_steps?: number
  max_budget?: number
  is_public?: boolean
  approval_config?: ApprovalConfig | null
  collaboration_config?: CollaborationConfig | null
  prompt_template_id?: string | null
  prompt_version_pinned?: number | null
  prompt_template_values?: Record<string, string> | null
  output_schema?: JsonSchema | null
  guardrails?: GuardrailsConfig | null
  memory_notes?: boolean
  memory_people?: boolean
}

/** Creating a multi-step agent: a name and its steps (it has no prompt of its own). */
export interface MultiStepAgentCreate {
  name: string
  description?: string
  pipeline: Record<string, unknown>[]
}

export interface AgentCreate {
  name: string
  description: string
  system_prompt: string
  model_preference: string
  tools: string[]
  max_steps: number
  max_budget: number
  is_public: boolean
  org_agent?: boolean
  approval_config?: ApprovalConfig
}

export interface AgentExport {
  export_version: number
  name: string
  description: string | null
  system_prompt: string
  model_preference: string
  tools: string[]
  max_steps: number
  max_budget: number
  is_public: boolean
  /** A multi-step agent: its steps, naming keys of step_agents… */
  /** The steps as the API takes them (the server numbers them). */
  pipeline?: Record<string, unknown>[]
  /** …and the agents those steps run, carried in the file. */
  step_agents?: Record<string, Record<string, unknown>>
}

export interface MarketplaceAgentOut {
  id: string
  name: string
  description: string | null
  model_preference: string
  tools: string[]
  clone_count: number
  avg_rating: number
  review_count: number
  /** A public name ("Long N."), never the account's id or full name. */
  creator_name: string
  /** The viewer published it. */
  is_mine: boolean
  /** A multi-step agent: how many steps it has. */
  step_count?: number | null
  created_at: string
  updated_at: string
}

export interface MarketplaceFilters {
  search?: string
  model?: string
  tool?: string
}

export interface AgentVersionSummary {
  version: number
  name: string
  model_preference: string
  created_at: string
  /** The fields this version changed against the one before it; null for the oldest kept. */
  changed: string[] | null
}

export interface AgentVersionOut {
  id: string
  agent_id: string
  version: number
  name: string
  description: string | null
  system_prompt: string
  model_preference: string
  tools: string[]
  max_steps: number
  max_budget: number
  is_public: boolean
  /** A multi-step agent's steps at this version. */
  pipeline?: import('~/types/pipeline').PipelineStepDef[] | null
  created_at: string
}

export interface AgentVersionDiff {
  field: string
  old: string | number | boolean | string[] | import('~/types/pipeline').PipelineStepDef[] | Record<string, unknown> | null
  new: string | number | boolean | string[] | import('~/types/pipeline').PipelineStepDef[] | Record<string, unknown> | null
}

/** GET /agents/team-map: how the agents in view fit together. */
export interface TeamMapAgentRef {
  id: string
  name: string
}

export interface TeamMapDelegate extends TeamMapAgentRef {
  /** The agents it may call (decided at run time), in view. */
  collaborators: TeamMapAgentRef[]
}

export interface TeamMapStep {
  step_number: number
  type: 'agent' | 'parallel' | 'approval'
  /** Its agent, or a parallel step's branches; none for an approval. */
  agents: TeamMapAgentRef[]
}

/** Agents that run the same steps, once. */
export interface TeamMapChain {
  steps: TeamMapStep[]
  agents: TeamMapAgentRef[]
}

export interface TeamMap {
  counts: { total: number, delegates: number, multi_step: number, single: number }
  delegates: TeamMapDelegate[]
  multi_step: TeamMapChain[]
}
