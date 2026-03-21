import type { RunStatus } from '~/types/run'

export type ABTestStatus = 'draft' | 'running' | 'completed' | 'failed' | 'cancelled'

export interface ABTestOut {
  id: string
  agent_id: string
  name: string
  description: string | null
  status: ABTestStatus
  variant_count: number
  task_count: number
  completed_runs: number
  total_runs: number
  error_message: string | null
  started_at: string | null
  completed_at: string | null
  created_at: string
  updated_at: string
}

export interface VariantOut {
  id: string
  test_id: string
  name: string
  system_prompt: string | null
  model: string | null
  variant_order: number
  avg_cost: number | null
  avg_tokens: number | null
  avg_duration_ms: number | null
  avg_output_length: number | null
  success_rate: number | null
  total_runs: number
  created_at: string
}

export interface TaskAttachmentOut {
  id: string
  filename: string
  content_type: string
  size: number
}

export interface ABTestDetailOut extends ABTestOut {
  variants: VariantOut[]
  tasks: string[]
  task_attachments: Record<string, TaskAttachmentOut[]> | null
}

export interface ABTestRunOut {
  id: string
  test_id: string
  variant_id: string
  run_id: string | null
  task_index: number
  task_text: string
  status: RunStatus | null
  total_cost: number | null
  total_tokens: number | null
  duration_ms: number | null
  output_length: number | null
  created_at: string
}

export interface VariantInput {
  name: string
  system_prompt?: string
  model?: string
}

export interface ABTestCreate {
  name: string
  description?: string
  variants: VariantInput[]
  tasks: string[]
}

export interface VariantFormItem {
  _key: number
  name: string
  system_prompt: string
  model: string
}
