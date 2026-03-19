export interface ToolOut {
  name: string
  display_name: string
  description: string
  input_schema: Record<string, unknown>
  category: string
  is_custom?: boolean
  is_mcp?: boolean
  mcp_server_name?: string | null
}
