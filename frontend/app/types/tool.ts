export interface ToolOut {
  name: string
  display_name: string
  description: string
  input_schema: Record<string, unknown>
  category: string
  is_custom?: boolean
  is_mcp?: boolean
  mcp_server_name?: string | null
  mcp_server_id?: string | null
  /** Its server was connected from the Apps page: the app's key. */
  mcp_app_key?: string | null
  /** An MCP tool's name on its server. */
  mcp_tool_name?: string | null
  /** Its server's last check failed: runs may not reach it. */
  mcp_server_error?: boolean
  /** A custom / MCP tool: 'personal' (your agents) or 'org' (the organization's agents). Built-in: null. */
  scope?: 'personal' | 'org' | null
  /** It changes or sends something outside the app (every MCP tool). */
  acts_outside?: boolean
  /** An MCP tool, as its server describes it (untrusted, for display). */
  mcp_risk?: 'read_only' | 'writes' | 'destructive' | null
  /** A custom / MCP tool: what it does — its method, or its server's word. */
  risk?: 'read_only' | 'writes' | 'destructive' | null
  /** Adding it to an agent makes the agent ask before running it. */
  asks_before?: boolean | null
}
