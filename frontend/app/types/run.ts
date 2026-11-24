import type { GuardrailEvent } from '~/types/guardrails'

export type RunStatus = 'pending' | 'running' | 'waiting_approval' | 'success' | 'error' | 'timeout' | 'cancelled'

/** One knowledge retrieval: pre-retrieval for the task, or a search_knowledge call. */
export interface RetrievalTrace {
  origin: 'prefetch' | 'tool'
  query: string
  candidates?: number
  /** ok = reranked; fallback = reranker failed, distance cutoff used; skipped = no candidates;
   * gated = nothing close enough to the question, reranker not called; few = no more candidates than are
   * returned, distance cutoff used (both prefetch only). */
  rerank?: 'ok' | 'fallback' | 'disabled' | 'skipped' | 'gated' | 'few'
  latency_ms?: number
  results: {
    id: string
    title: string
    relevance: number | null
    distance: number
    keyword_hit: boolean | null
    /** The query named this passage's document, so it skipped the relevance gate. */
    named?: boolean
  }[]
}

/** One action of the Browser Agent (backend app/tools/browser.py). */
export interface BrowserStep {
  n: number
  action: string
  url: string
  title: string
  detail: string
  /** Stored file name (`{id}_{filename}`) of the screenshot taken after the action. */
  screenshot?: string
}

export interface ToolCall {
  id: string
  name: string
  input: Record<string, unknown>
  result: string
  is_error: boolean
  retrieval?: RetrievalTrace
  browser?: BrowserStep
  /** Epoch ms when the call ran, and how long it took (newer runs). */
  started_at?: number
  duration_ms?: number
  /** Set when a guardrail acted on this call's result. */
  guardrail?: { check: string, action: string }
}

export interface MemoryUsed {
  content: string
  distance: number
}

export interface DebugTrace {
  system_prompt: string | null
  past_context?: string | null
  messages_count: number
  last_user_message: string | null
  raw_response_text: string | null
}

export interface ExecutionStep {
  step: number
  model: string
  stop_reason: string
  tokens: number
  input_tokens?: number
  output_tokens?: number
  cache_read_tokens?: number
  cache_write_tokens?: number
  cost?: number
  latency_ms?: number
  /** Epoch ms when the model call started (newer runs). */
  started_at?: number
  output: string
  tool_calls: ToolCall[]
  /** Structured output: whether this answer matched the agent's schema. */
  output_check?: { valid: boolean, errors: string[] }
  /** The owner's notes this run was given (Memory tab). Older runs: memories_used. */
  notes_used?: { id: string, content: string }[]
  /** What the agent remembered about the person this run talks to. */
  person_facts_used?: { id: string, content: string }[]
  memories_used?: MemoryUsed[]
  examples_used?: { id: string, task: string }[]
  /** Deep Research steps: brief | research | reflect | outline | write | verify */
  phase?: ResearchPhase
  retrieval?: RetrievalTrace[]
  debug?: DebugTrace
}

export interface RunAttachment {
  id: string
  filename: string
  content_type: string
  size: number
  source: 'upload' | 'tool'
}

/** A knowledge-base passage the answer cites with an inline [S#] marker. */
export interface KnowledgeSource {
  id: string
  title: string
  filename: string | null
  section: string | null
  kb_id: string | null
  doc_id: string | null
  /** Which passage of the document (runs before 2026-10-25 don't have it). */
  chunk_index?: number | null
  /** Web sources (Deep Research): the page URL. */
  url?: string | null
  snippet: string
}

export type RunMode = 'standard' | 'research'
export type ResearchDepth = 'quick' | 'standard' | 'deep'
export type ResearchPhase = 'brief' | 'research' | 'reflect' | 'outline' | 'write' | 'verify'

export interface ResearchSubQuestion {
  question: string
  queries: string[]
}

export interface ResearchClarification {
  question: string
  /** What the plan assumes until the user answers. */
  assumption: string
}

export interface ResearchPlan {
  title: string
  language: string
  objective: string
  subquestions: ResearchSubQuestion[]
  clarifications?: ResearchClarification[]
}

export interface ResearchAnswer {
  question: string
  answer: string
}

export interface ResearchPlanResponse {
  plan: ResearchPlan
  depth: ResearchDepth
  limits: { max_subquestions: number, queries_per_subquestion: number }
  /** Credits the run will reserve; null with the user's own API key. */
  credits: number | null
  model: string
}

export interface ResearchOptions {
  depth: ResearchDepth
  include_kb: boolean
  /** A reviewed plan — researched as is, without planning again. */
  plan?: ResearchPlan
  answers?: ResearchAnswer[]
}

/** Embedding / rerank calls made for a run — platform cost, not billed. */
export interface RetrievalUsage {
  embedding_calls: number
  /** Estimated when the provider reports no usage (Gemini). */
  embedding_tokens: number
  rerank_calls: number
  rerank_input_tokens: number
  rerank_output_tokens: number
  cost: number
}

export interface RunOut {
  /** Whose run, by name, when it isn't yours (you manage its agent). */
  run_by?: string | null
  id: string
  agent_id: string
  agent_name: string | null
  status: RunStatus
  task: string
  result: string | null
  error_message: string | null
  steps: ExecutionStep[] | null
  total_tokens: number | null
  total_cost: number | null
  credits_used: number | null
  model_used: string | null
  duration_ms: number | null
  attachments: RunAttachment[] | null
  rating: number | null
  sources?: KnowledgeSource[] | null
  mode?: RunMode
  /** Set when the run was started from outside: an MCP client or another agent (A2A). */
  origin?: 'mcp' | 'a2a' | 'eval' | 'webhook' | 'widget' | null
  /** A run made by another run (a step, a delegation): that run. */
  parent_run_id?: string | null
  /** Sub-agent runs it made (delegation); its team is on its page. */
  sub_agent_runs?: number
  /** Where it came from (backend api/v1/runs.RUN_SOURCES). */
  source?: RunSource | null
  /** A chat turn's conversation. */
  session_id?: string | null
  /** Run detail only: how long it waited for a person to approve its tools (part of duration_ms). */
  waited_ms?: number | null
  schedule_id?: string | null
  batch_id?: string | null
  research?: ResearchOptions | null
  retrieval_usage?: RetrievalUsage | null
  /** Structured output: the parsed answer (agents with an output schema). */
  output?: Record<string, unknown> | null
  guardrail_events?: GuardrailEvent[] | null
  /** Tools its agent has that this run couldn't use (it went on without them). */
  missing_tools?: string[] | null
  /** A run made by a step of a multi-step agent's run: that step's number. */
  pipeline_step?: number | null
  /** Run detail of a multi-step agent's run: its steps, where it is, what its steps cost. */
  pipeline_view?: {
    steps: import('~/types/pipeline').PipelineStepDef[]
    current_step: number
    total_steps: number
    credits: number
    /** Steps that didn't run: their condition wasn't met, or they failed and the run went on. */
    skipped?: number[]
    cost: number
  } | null
  /** …and the runs its steps made, oldest first. */
  child_runs?: StepRun[] | null
  is_tree_node?: boolean
  /** The Prompt Library prompt (and version) its instructions came from;
   * the name only when you see that prompt. */
  prompt_template_id?: string | null
  prompt_version?: number | null
  prompt_name?: string | null
  created_at: string
  started_at?: string | null
  completed_at: string | null
}

/** "manual": started here (Run, New run, Run again); "step": made by another run. */
export type RunSource = 'manual' | 'chat' | 'schedule' | 'batch' | 'step' | 'widget' | 'webhook' | 'api' | 'eval'

export interface RunFilters {
  status?: string
  agent?: string
  /** Text in what was asked. */
  q?: string
  /** Where they came from (default: all but step runs). */
  source?: Exclude<RunSource, 'eval'>
  /** Only the runs of one schedule (from its card: /runs?schedule=…). */
  schedule?: string
  model?: string
  datePreset?: string
  /** A range of whole UTC days, YYYY-MM-DD (from Analytics); wins over datePreset. */
  from?: string
  to?: string
  /** 'local': from / to are the viewer's own days (from Activity), not UTC ones. */
  days?: 'local'
  /** Why it failed (backend core/run_reasons), with status "failed". */
  reason?: string
  /** With an agent you manage: everyone's runs on it, not only yours. */
  everyone?: boolean
  /** 'all': every run, one by one; otherwise one line per piece of work (when the filters allow). */
  view?: 'all'
  /** Only the runs of one list (batch) or one conversation: a line opened. */
  batch?: string
  session?: string
}

/** The runs page by piece of work (backend api/v1/run_groups.py). */
export type RunGroupKind = 'list' | 'chat' | 'schedule' | 'run'

export interface RunGroup {
  kind: RunGroupKind
  /** The list (batch), conversation, schedule — or the run itself. */
  ref: string
  agent_id: string
  agent_name: string
  /** A conversation's or schedule's name, a run's task; null for a list. */
  title: string | null
  runs: number
  done: number
  failed: number
  running: number
  waiting: number
  stopped: number
  credits: number
  error: string | null
  first_at: string
  last_at: string
  run_id: string | null
}

export interface RunGroupDay {
  /** YYYY-MM-DD, in the viewer's time zone. */
  day: string
  runs: number
  credits: number
  failed: number
  groups: RunGroup[]
}

export interface RunAttention {
  waiting: { run_id: string, agent_id: string, agent_name: string, task: string, since: string }[]
  waiting_total: number
  running: number
  failing_schedules: { schedule_id: string, agent_id: string, agent_name: string, title: string, failures: number, error: string | null, next_run_at: string | null }[]
}

export interface RunTreeNode {
  id: string
  agent_id: string
  agent_name: string | null
  parent_run_id: string | null
  depth: number
  status: RunStatus
  total_cost: number
  credits_used: number
  total_tokens: number
  created_at: string | null
  started_at?: string | null
  completed_at?: string | null
  duration_ms?: number | null
  /** A multi-step agent's step that made this run. */
  pipeline_step?: number | null
  /** Ran at the same time as its siblings in this group (RunTree.parallel_groups). */
  parallel_group?: string | null
  /** The task it was given, and how its answer starts (first 300 characters). */
  task?: string | null
  result?: string | null
}

/** Runs of one parent that ran at the same time: a fan-out, a parallel step. */
export interface RunTreeParallelGroup {
  id: string
  parent_run_id: string
  run_ids: string[]
  /** First start to last end. */
  wall_ms: number
  /** Their times added up: what they'd have taken one after another. */
  sum_ms: number
  running: boolean
}

/** A note the agents of the tree shared (read_shared_state / write_shared_state). */
export interface RunSharedNote {
  key: string
  /** Cut at 2,000 characters when `truncated`. */
  value: string
  truncated: boolean
  version: number
  written_by_agent: string | null
  written_by_run_id: string | null
  updated_at: string | null
}

export interface RunTree {
  root_run_id: string
  node_count: number
  total_credits: number
  total_cost: number
  nodes: RunTreeNode[]
  parallel_groups?: RunTreeParallelGroup[]
  shared_notes?: RunSharedNote[]
  /** A delegation tree's clock: the root's deadline, and the time kept for it to answer after its sub-agents. */
  deadline_seconds?: number | null
  fan_in_reserve_seconds?: number | null
}

export type RunEventType = 'status_change' | 'step_start' | 'tool_call' | 'tool_result' | 'text_delta' | 'approval_needed' | 'research_progress' | 'pipeline_progress' | 'artifact' | 'browser' | 'done'

/** A run made by one step of a multi-step agent's run. */
export interface StepRun {
  id: string
  agent_name?: string | null
  status: RunStatus
  result?: string | null
  error_message?: string | null
  duration_ms?: number | null
  credits_used?: number | null
  /** The step it was made for (null: a run from before steps were recorded). */
  step: number | null
}

export interface RunEvent {
  event: RunEventType
  data: Record<string, unknown>
  /** Order of the event within its run (replayed on reconnect; duplicates are skipped). */
  seq?: number
}

export type RunFeedbackReason = 'wrong' | 'incomplete' | 'ignored_instructions' | 'format' | 'too_long' | 'other'

/** Why an answer was rated down (kept with a thumbs-down only). */
export interface RunFeedback {
  reason: RunFeedbackReason
  comment?: string | null
}
