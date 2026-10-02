/** A past run the agent learns from (dynamic few-shot). */
export interface AgentExample {
  id: string
  agent_id: string
  run_id: string | null
  task: string
  approach: string | null
  answer: string
  source: string
  is_active: boolean
  /** False until the example has an embedding; it is not recalled before that. */
  is_indexed: boolean
  created_at: string
}

/** A thumbs-up run that is not an example yet. */
export interface ExampleSuggestion {
  run_id: string
  task: string
  result_preview: string
  completed_at: string | null
}
