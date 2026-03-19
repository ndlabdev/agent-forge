import * as v from 'valibot'

// Synced with backend: app/schemas/mcp_server.py

export const mcpServerSchema = v.object({
  name: v.pipe(
    v.string(),
    v.nonEmpty('Name is required'),
    v.trim(),
    v.minLength(2, 'Name must be at least 2 characters'),
    v.maxLength(100, 'Name must be at most 100 characters')
  ),
  url: v.pipe(
    v.string(),
    v.nonEmpty('URL is required'),
    v.regex(/^https?:\/\//, 'URL must start with http:// or https://'),
    v.maxLength(2000, 'URL must be at most 2000 characters')
  ),
  transport: v.pipe(
    v.string(),
    v.nonEmpty('Transport is required')
  ),
  auth_type: v.string(),
  auth_token: v.string(),
  auth_header_name: v.string(),
  auth_key: v.string(),
  auth_username: v.string(),
  auth_password: v.string(),
  headers_json: v.pipe(
    v.string(),
    v.maxLength(5000, 'Headers must be at most 5000 characters')
  ),
  org_server: v.boolean()
})

export type McpServerForm = v.InferOutput<typeof mcpServerSchema>
