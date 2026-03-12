import * as v from 'valibot'

// Synced with backend: app/schemas/run.py

export const runSchema = v.object({
  agent_id: v.pipe(
    v.string(),
    v.nonEmpty('Agent is required')
  ),
  task: v.pipe(
    v.string(),
    v.nonEmpty('Task is required'),
    v.trim(),
    v.nonEmpty('Task cannot be only whitespace'),
    v.maxLength(10000, 'Task must be at most 10,000 characters')
  )
})

export type RunForm = v.InferOutput<typeof runSchema>
