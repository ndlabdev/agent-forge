import listings from '~/utils/gallery-official.json'
import type { GalleryCategory, ListingKind } from '~/types/gallery'

/** An official listing as the public /templates pages show it — exported from
 * the repo's listing files by backend/scripts/export_gallery.py (a backend
 * test keeps it current). */
export interface PublicListing {
  slug: string
  kind: ListingKind
  name: string
  summary: string
  description: string
  category: GalleryCategory
  icon: string
  tools: string[]
  asks_before: string[]
  needs_plan: 'pro' | null
  steps: { name: string | null, agent: string | null, tools: string[] }[] | null
  requirements: { secrets?: string[], knowledge?: string, note?: string }
  tests: number
  tested: { passed: number, total: number, model: string, date: string } | null
  example: { input: string, output: string, model: string, date: string, note?: string } | null
}

export const PUBLIC_LISTINGS = listings as PublicListing[]

export function publicListing(slug: string): PublicListing | undefined {
  return PUBLIC_LISTINGS.find(l => l.slug === slug)
}

/** A one-line description for search results and link previews (≤ 155 characters). */
export function seoDescription(listing: PublicListing): string {
  const text = listing.summary
  return text.length <= 155 ? text : `${text.slice(0, 152).replace(/\s+\S*$/, '')}…`
}
