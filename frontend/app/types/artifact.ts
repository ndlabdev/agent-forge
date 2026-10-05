export type ArtifactType = 'chart' | 'table' | 'diagram' | 'document' | 'html'

export interface ChartSpec {
  kind: 'bar' | 'line' | 'area' | 'donut'
  labels: string[]
  series: { name: string, values: number[] }[]
  unit: string
  x_label: string
  y_label: string
  stacked: boolean
}

export interface TableSpec {
  columns: { label: string, type: 'text' | 'number' | 'percent' | 'currency' | 'date', unit: string }[]
  rows: string[][]
}

export interface DataCheck {
  status: 'verified' | 'partial' | 'unverified' | 'no_numbers'
  checked: number
  grounded: number
  missing: string[]
}

export interface Artifact {
  id: string
  root_id: string
  version: number
  latest_version: number
  run_id: string | null
  updated_in_run_id?: string | null
  agent_id: string
  type: ArtifactType
  title: string
  spec: ChartSpec | TableSpec | { syntax: 'mermaid', code: string } | { markdown: string } | { html: string }
  data_check: DataCheck | null
  warnings: string[]
  sources: string[]
  created_at: string | null
  versions?: { id: string, version: number, created_at: string | null }[]
}
