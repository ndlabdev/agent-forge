import * as v from 'valibot'

// Synced with backend: app/schemas/custom_tool.py

export const customToolSchema = v.object({
  name: v.pipe(
    v.string(),
    v.nonEmpty('Name is required'),
    v.regex(/^[a-z][a-z0-9_]{1,48}[a-z0-9]$/, 'Must start with a letter, use only lowercase letters, digits, and underscores (3-50 chars)'),
    v.maxLength(50, 'Name must be at most 50 characters')
  ),
  display_name: v.pipe(
    v.string(),
    v.nonEmpty('Display name is required'),
    v.trim(),
    v.maxLength(100, 'Display name must be at most 100 characters')
  ),
  description: v.pipe(
    v.string(),
    v.nonEmpty('Description is required'),
    v.maxLength(2000, 'Description must be at most 2000 characters')
  ),
  http_method: v.pipe(
    v.string(),
    v.nonEmpty('HTTP method is required')
  ),
  url_template: v.pipe(
    v.string(),
    v.nonEmpty('URL is required'),
    v.regex(/^https?:\/\//, 'URL must start with http:// or https://'),
    v.maxLength(2000, 'URL must be at most 2000 characters')
  ),
  headers_json: v.pipe(
    v.string(),
    v.maxLength(5000, 'Headers must be at most 5000 characters')
  ),
  body_json: v.pipe(
    v.string(),
    v.maxLength(10000, 'Body template must be at most 10000 characters')
  ),
  query_params_json: v.pipe(
    v.string(),
    v.maxLength(5000, 'Query params must be at most 5000 characters')
  ),
  auth_type: v.string(),
  auth_token: v.string(),
  auth_header_name: v.string(),
  auth_key: v.string(),
  auth_username: v.string(),
  auth_password: v.string(),
  timeout_seconds: v.pipe(
    v.number(),
    v.minValue(1, 'Must be at least 1'),
    v.maxValue(30, 'Must be at most 30')
  ),
  org_tool: v.boolean()
})

export type CustomToolForm = v.InferOutput<typeof customToolSchema>
