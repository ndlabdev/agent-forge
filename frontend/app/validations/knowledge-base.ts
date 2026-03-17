import * as v from 'valibot'

// Synced with backend: app/schemas/knowledge_base.py

export const kbSchema = v.object({
  name: v.pipe(
    v.string(),
    v.nonEmpty('Name is required'),
    v.trim(),
    v.maxLength(200, 'Name must be at most 200 characters')
  ),
  description: v.optional(v.pipe(
    v.string(),
    v.maxLength(5000, 'Description must be at most 5000 characters')
  ))
})

export type KBForm = v.InferOutput<typeof kbSchema>
