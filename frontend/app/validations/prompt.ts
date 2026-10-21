import * as v from 'valibot'

const VAR_NAME = /^[a-zA-Z_][a-zA-Z0-9_]*$/
const TAG = /^[a-z0-9][a-z0-9-]*$/
const SLUG = /^[a-z0-9][a-z0-9-]*$/
// The Gallery's shelves and "other"; any Lucide icon (backend schemas/prompt_template.py).
const CATEGORY = v.picklist(['support', 'research', 'sales', 'operations', 'engineering', 'content', 'data', 'other'], 'Pick a category')
const ICON = v.pipe(v.string(), v.regex(/^i-lucide-[a-z0-9]+(-[a-z0-9]+)*$/, 'Pick an icon'), v.maxLength(50))

export const promptVariableSchema = v.pipe(
  v.object({
    name: v.pipe(
      v.string(),
      v.nonEmpty('Name required'),
      v.maxLength(50, 'Max 50 chars'),
      v.regex(VAR_NAME, 'Letters, digits, underscore; must start with letter/_'),
      v.check(s => !s.toUpperCase().startsWith('SECRET_'), 'SECRET_ names are reserved')
    ),
    required: v.boolean(),
    default: v.union([v.null(), v.pipe(v.string(), v.maxLength(5000))]),
    description: v.union([v.null(), v.pipe(v.string(), v.maxLength(200))]),
    type: v.optional(v.picklist(['text', 'long_text', 'choice'])),
    options: v.optional(v.union([v.null(), v.pipe(v.array(v.pipe(v.string(), v.nonEmpty(), v.maxLength(100))), v.maxLength(20, 'Max 20 options'))])),
    example: v.optional(v.union([v.null(), v.pipe(v.string(), v.maxLength(500))]))
  }),
  // A choice: 2–20 different options, and a default (if any) among them (backend schemas/prompt_template.py).
  v.forward(v.check(x => x.type !== 'choice' || ((x.options?.length ?? 0) >= 2 && new Set(x.options).size === x.options!.length),
    'Give at least 2 different options'), ['options']),
  v.forward(v.check(x => x.type !== 'choice' || !x.default || !!x.options?.includes(x.default),
    'The default must be one of the options'), ['default'])
)

export const promptCreateSchema = v.object({
  name: v.pipe(v.string(), v.nonEmpty('Name required'), v.maxLength(200)),
  description: v.pipe(v.string(), v.maxLength(2000)),
  content: v.pipe(
    v.string(),
    v.nonEmpty('Content required'),
    v.maxLength(50_000, 'Content too large (max ~50KB)')
  ),
  variables: v.pipe(v.array(promptVariableSchema), v.maxLength(30, 'Max 30 variables')),
  category: CATEGORY,
  icon: ICON,
  tags: v.pipe(
    v.array(v.pipe(v.string(), v.regex(TAG, 'Lowercase + dashes only'), v.maxLength(30))),
    v.maxLength(10, 'Max 10 tags')
  ),
  changelog: v.union([v.null(), v.pipe(v.string(), v.maxLength(500))])
})

export type PromptCreateForm = v.InferOutput<typeof promptCreateSchema>

export const promptUpdateSchema = v.pipe(
  v.object({
    name: v.optional(v.pipe(v.string(), v.nonEmpty(), v.maxLength(200))),
    description: v.optional(v.union([v.null(), v.pipe(v.string(), v.maxLength(2000))])),
    category: v.optional(CATEGORY),
    icon: v.optional(ICON),
    tags: v.optional(v.pipe(
      v.array(v.pipe(v.string(), v.regex(TAG), v.maxLength(30))),
      v.maxLength(10)
    )),
    is_active: v.optional(v.boolean())
  }),
  v.check(
    o => Object.values(o).some(val => val !== undefined),
    'At least one field must be provided'
  )
)

export const promptVersionCreateSchema = v.object({
  content: v.pipe(v.string(), v.nonEmpty('Content required'), v.maxLength(50_000)),
  variables: v.pipe(v.array(promptVariableSchema), v.maxLength(30)),
  changelog: v.union([v.null(), v.pipe(v.string(), v.maxLength(500))])
})

export const promptPublishSchema = v.object({
  slug: v.union([
    v.null(),
    v.pipe(v.string(), v.minLength(4), v.maxLength(120), v.regex(SLUG, 'Lowercase + dashes only'))
  ])
})

export type PromptPublishForm = v.InferOutput<typeof promptPublishSchema>
