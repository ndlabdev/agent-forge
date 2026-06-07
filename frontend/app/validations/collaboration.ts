import * as v from 'valibot'

// Synced with backend: app/schemas/collaboration.py CollaborationConfigUpdate

export const MAX_ALLOWED_AGENTS = 20

export const collaborationConfigSchema = v.pipe(
  v.object({
    enabled: v.boolean(),
    allowed_agent_ids: v.pipe(
      v.array(v.string()),
      v.maxLength(MAX_ALLOWED_AGENTS, `Maximum ${MAX_ALLOWED_AGENTS} collaborators`)
    ),
    pattern: v.literal('sequential')
  }),
  v.forward(
    v.check(
      input => !input.enabled || input.allowed_agent_ids.length > 0,
      'Select at least one collaborator when collaboration is enabled'
    ),
    ['allowed_agent_ids']
  )
)

export type CollaborationConfigForm = v.InferOutput<typeof collaborationConfigSchema>
