export interface ToolOut {
  name: string
  display_name: string
  description: string
  input_schema: Record<string, unknown>
  category: string
  is_custom?: boolean
  is_mcp?: boolean
  mcp_server_name?: string | null
  /** A custom / MCP tool: 'personal' (your agents) or 'org' (the organization's agents). Built-in: null. */
  scope?: 'personal' | 'org' | null
}
