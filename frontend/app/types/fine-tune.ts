export type DatasetStatus = 'draft' | 'ready' | 'archived'
export type FineTuneJobStatus = 'pending' | 'validating' | 'running' | 'succeeded' | 'failed' | 'cancelled'

export interface DatasetOut {
  id: string
  agent_id: string
  name: string
  description: string | null
  run_count: number
  status: DatasetStatus
  created_at: string
  updated_at: string
}

export interface DatasetCreate {
  name: string
  description?: string | null
}

export interface DatasetUpdate {
  name?: string
  description?: string | null
  status?: DatasetStatus
}

export interface DatasetRunOut {
  id: string
  dataset_id: string
  run_id: string
  created_at: string
  task: string | null
  model_used: string | null
}

export interface DatasetRunAddResult {
  added: number
  skipped_duplicate: number
  skipped_invalid: number
}

export interface FineTuneJobOut {
  id: string
  agent_id: string
  dataset_id: string | null
  openai_job_id: string | null
  openai_model_id: string | null
  base_model: string
  status: FineTuneJobStatus
  training_file_id: string | null
  trained_tokens: number | null
  epochs: number
  run_count: number
  error_message: string | null
  started_at: string | null
  completed_at: string | null
  created_at: string
  updated_at: string
}

export interface FineTuneJobCreate {
  dataset_id: string
  base_model?: string
  epochs?: number
}

export interface RatedRunItem {
  id: string
  task: string
  status: string
  rating: number
  model_used: string | null
  created_at: string | null
}
