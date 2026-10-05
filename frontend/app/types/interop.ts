export interface InteropSettings {
  mcp: boolean
  a2a: boolean
  tool_name: string | null
  tool_description: string | null
  effective_tool_name: string
  urls: { mcp_gateway: string, mcp_agent: string, a2a: string, a2a_card: string }
  calls: { mcp: number, a2a: number }
  blocked_reason: string | null
  side_effect_tools: string[]
}

export interface InteropUpdate {
  mcp: boolean
  a2a: boolean
  tool_name?: string | null
  tool_description?: string | null
}
