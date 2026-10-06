export interface TraceExport {
  id: string
  name: string
  endpoint: string
  /** Header values are write-only: only their names come back. */
  header_names: string[]
  include_content: boolean
  enabled: boolean
  last_status: 'ok' | 'error' | null
  last_error: string | null
  last_export_at: string | null
  created_at: string
}

export interface TraceExportCreate {
  name: string
  endpoint: string
  headers?: Record<string, string>
  include_content: boolean
  enabled?: boolean
}

export type TraceExportUpdate = Partial<TraceExportCreate>

export interface TraceTestResult {
  ok: boolean
  message: string
  trace_id: string
}
