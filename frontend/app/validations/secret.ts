import * as v from 'valibot'

// Synced with backend: app/schemas/secret.py

/** "accounts.example.com, https://shop.example.org/login" → hostnames. */
export function parseSites(text: string): string[] {
  return text.split(/[\s,]+/)
    .map(s => s.trim().toLowerCase().replace(/^[a-z]+:\/\//, '').split('/')[0]!.split(':')[0]!.replace(/^\*\./, '').replace(/\.$/, ''))
    .filter(Boolean)
}

const HOST = /^(?=.{1,253}$)([a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,63}$/

const browserSites = v.pipe(
  v.string(),
  v.check(text => parseSites(text).every(h => HOST.test(h)), 'Enter website hostnames, like accounts.example.com'),
  v.check(text => parseSites(text).length <= 10, 'At most 10 sites')
)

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
  ),
  sites: browserSites
})

export type SecretCreateForm = v.InferOutput<typeof secretCreateSchema>

// Blank value / description keep the current ones; sites are always sent (empty clears them).
export const secretUpdateSchema = v.object({
  value: v.pipe(
    v.string(),
    v.maxLength(5000, 'Value must be at most 5000 characters')
  ),
  description: v.pipe(
    v.string(),
    v.maxLength(500, 'Description must be at most 500 characters')
  ),
  sites: browserSites
})

export type SecretUpdateForm = v.InferOutput<typeof secretUpdateSchema>
