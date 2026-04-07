import * as v from 'valibot'

// Synced with backend: app/schemas/secret.py

export const secretCreateSchema = v.object({
  name: v.pipe(
    v.string(),
    v.nonEmpty('Name is required'),
    v.regex(/^[A-Za-z_][A-Za-z0-9_]*$/, 'Only letters, numbers, and underscores. Must start with a letter or underscore.'),
    v.maxLength(100, 'Name must be at most 100 characters')
  ),
  value: v.pipe(
    v.string(),
    v.nonEmpty('Value is required'),
    v.maxLength(5000, 'Value must be at most 5000 characters')
  ),
  description: v.pipe(
    v.string(),
    v.maxLength(500, 'Description must be at most 500 characters')
  )
})

export type SecretCreateForm = v.InferOutput<typeof secretCreateSchema>

export const secretUpdateSchema = v.pipe(
  v.object({
    value: v.pipe(
      v.string(),
      v.maxLength(5000, 'Value must be at most 5000 characters')
    ),
    description: v.pipe(
      v.string(),
      v.maxLength(500, 'Description must be at most 500 characters')
    )
  }),
  v.check(
    input => (input.value?.trim().length ?? 0) > 0 || (input.description?.trim().length ?? 0) > 0,
    'At least one of value or description must be provided'
  )
)

export type SecretUpdateForm = v.InferOutput<typeof secretUpdateSchema>
