export type RunEventType = 'status_change' | 'step_start' | 'tool_call' | 'tool_result' | 'done'

export interface RunEvent {
  event: RunEventType
  data: Record<string, unknown>
}
