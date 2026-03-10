import * as v from 'valibot'

// Synced with backend: app/schemas/org.py

export const createOrgSchema = v.object({
  name: v.pipe(
    v.string(),
    v.trim(),
    v.nonEmpty('Organization name is required'),
    v.minLength(2, 'Name must be at least 2 characters'),
    v.maxLength(200, 'Name must be at most 200 characters')
  ),
  slug: v.pipe(
    v.string(),
    v.trim(),
    v.nonEmpty('Slug is required'),
    v.minLength(2, 'Slug must be at least 2 characters'),
    v.maxLength(100, 'Slug must be at most 100 characters'),
    v.regex(/^[a-z0-9]+(?:-[a-z0-9]+)*$/, 'Slug must be lowercase, alphanumeric with hyphens only')
  )
})

export const inviteMemberSchema = v.object({
  email: v.pipe(
    v.string(),
    v.nonEmpty('Email is required'),
    v.email('Invalid email address')
  )
})

export type CreateOrgForm = v.InferOutput<typeof createOrgSchema>
export type InviteMemberForm = v.InferOutput<typeof inviteMemberSchema>
