export interface ToolOut {
  name: string
  display_name: string
  description: string
  input_schema: Record<string, unknown>
  category: string
  is_custom?: boolean
}
