import * as v from 'valibot'
import { VALID_SCOPES } from '~/utils/constants'

// Synced with backend: app/schemas/platform_key.py

export const platformKeySchema = v.object({
  name: v.pipe(
    v.string(),
    v.nonEmpty('Name is required'),
    v.trim(),
    v.maxLength(100, 'Name must be at most 100 characters')
  ),
  scopes: v.pipe(
    v.array(v.picklist(VALID_SCOPES)),
    v.minLength(1, 'At least one scope is required')
  ),
  expires_in_days: v.optional(v.nullable(v.pipe(
    v.number(),
    v.minValue(1, 'Must be at least 1 day'),
    v.maxValue(365, 'Must be at most 365 days')
  ))),
  // Whose agents it reaches: an organization's; null = your personal agents (backend core/key_scope)
  org_id: v.optional(v.nullable(v.string())),
  // Over the API and MCP / A2A: null = every agent of its space
  agent_ids: v.optional(v.nullable(v.pipe(
    v.array(v.string()),
    v.minLength(1, 'Pick at least one agent'),
    v.maxLength(50, 'At most 50 agents')
  )))
})

export type PlatformKeyForm = v.InferOutput<typeof platformKeySchema>
