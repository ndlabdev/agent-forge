export type ListingKind = 'agent' | 'multi_step' | 'prompt'
export type GalleryCategory = 'support' | 'research' | 'sales' | 'operations' | 'engineering' | 'content' | 'data'
export type GallerySort = 'popular' | 'rating' | 'new' | 'name'

export interface GalleryFilters {
  q?: string
  kind?: ListingKind
  source?: 'official' | 'community'
  category?: GalleryCategory
  sort?: GallerySort
}

export interface GalleryCard {
  slug: string
  publisher: string
  rating: { average: number, count: number, score: number } | null
  kind: ListingKind
  official: boolean
  name: string
  summary: string
  category: GalleryCategory
  icon: string
  version: number
  tools: string[]
  asks_before: string[]
  needs_plan: 'pro' | 'business' | null
  tests: number
  tested: { passed: number, total: number, model: string, date: string } | null
  has_example: boolean
  used_by: number
  updated_at: string
}

export interface GalleryStepView {
  name: string | null
  type: 'agent' | 'parallel' | 'approval'
  agent: { name: string, system_prompt: string, tools: string[] } | null
  task: string | null
  branches: ({ name: string, system_prompt: string, tools: string[] } | null)[] | null
  approval: string | null
}

export interface GalleryListing extends GalleryCard {
  description: string | null
  /** Community listings: the other sites its text names. */
  names_sites?: string[]
  agent?: {
    system_prompt: string
    model_preference: string
    max_steps: number
    max_budget: number
    has_output_schema: boolean
    steps: GalleryStepView[] | null
  }
  prompt?: {
    content: string
    variables: { name: string, required?: boolean, default?: string | null, description?: string | null }[]
  }
  requirements: { secrets?: string[], knowledge?: string | null, note?: string | null, apps?: string[] }
  example: { input: string, output: string, model: string, date: string, note?: string } | null
  evals: { input: string, checks: string[] }[]
  versions: { version: number, changelog: string | null, published_at: string }[]
}

export type ToolState = 'ok' | 'needs_plan' | 'unavailable'

export interface GalleryCheck {
  plan: string
  tools: { name: string, status: ToolState }[]
  asks_before: string[]
  secrets: { name: string, have: boolean }[]
  knowledge: string | null
  /** Apps it works with: connected in the new agent's space (their actions that are on join it), or not yet. */
  apps?: { key: string, name: string, icon: string, connected: boolean, tools: number }[]
  tests: number
  tests_available: boolean
  installs: { agent_id: string | null, prompt_template_id: string | null, version: number, created_at: string, name: string | null }[]
}

export interface InstallBody {
  name?: string
  ask_before?: string[]
  add_tests?: boolean
  org_agent?: boolean
}

export interface InstallMeta {
  left_out: string[]
  needs_plan: string[]
  asks_before: string[]
  tests: number
  tests_skipped: string | null
  /** Apps it works with: how many of their actions it got, or not connected. */
  apps?: { key: string, name: string, connected: boolean, added: number }[]
}

export interface GalleryUpdate {
  install_id: string
  agent_id: string
  agent_name: string
  listing: { slug: string, name: string, kind: ListingKind, icon: string }
  from_version: number
  to_version: number
  in_place: boolean
}

export interface GallerySettingsView {
  system_prompt: string
  model_preference: string
  tools: string[]
  max_steps: number
  max_budget: number
  output_schema: Record<string, unknown> | null
  steps: string[] | null
}

export interface GalleryUpdateDiff {
  from_version: number
  to_version: number
  in_place: boolean
  changelog: { version: number, changelog: string | null }[]
  before: GallerySettingsView
  after: GallerySettingsView
  changed: (keyof GallerySettingsView)[]
  tests: { before: number, after: number, changed: boolean }
  your_changes: string[]
}

export interface PublishBody {
  agent_id?: string
  prompt_template_id?: string
  name: string
  summary: string
  description?: string
  category: GalleryCategory
  icon?: string
  changelog?: string
}

export interface PublishPreview {
  kind: ListingKind
  snapshot: Record<string, unknown>
  requirements: { note?: string }
  blocking: string[]
  flags: string[]
  left_out_tools: string[]
  names_sites: string[]
  auto_publish_possible: boolean
}

export interface PublishResult {
  slug: string
  listing_status: 'published' | 'in_review' | 'rejected'
  version: number
  review_status: 'published' | 'pending' | 'rejected'
  flags: string[]
}

export interface MyListing {
  slug: string
  name: string
  kind: ListingKind
  status: 'published' | 'in_review' | 'rejected' | 'hidden' | 'removed'
  review_note: string | null
  current_version: number
  latest: { version: number, review_status: 'published' | 'pending' | 'rejected', flags: string[] } | null
  source_agent_id: string | null
  source_prompt_id: string | null
}

export interface ListingReview {
  id: string
  rating: number
  comment: string | null
  version: number
  by: string
  created_at: string
  updated_at: string
}

export interface MyReviewState {
  review: ListingReview | null
  runs: number
  needed: number
  yours: boolean
  can_review: boolean
}

export type ReportReason = 'harmful' | 'steals_data' | 'misleading' | 'spam' | 'privacy' | 'other'
