import type { GalleryCategory, ListingKind } from '~/types/gallery'

export const GALLERY_CATEGORIES: { value: GalleryCategory, label: string, icon: string }[] = [
  { value: 'support', label: 'Support', icon: 'i-lucide-life-buoy' },
  { value: 'research', label: 'Research', icon: 'i-lucide-search' },
  { value: 'sales', label: 'Sales', icon: 'i-lucide-handshake' },
  { value: 'operations', label: 'Operations', icon: 'i-lucide-settings-2' },
  { value: 'engineering', label: 'Engineering', icon: 'i-lucide-code' },
  { value: 'content', label: 'Content', icon: 'i-lucide-pen-line' },
  { value: 'data', label: 'Data', icon: 'i-lucide-chart-bar' }
]

export const CATEGORY_LABEL: Record<string, string> = Object.fromEntries(
  GALLERY_CATEGORIES.map(c => [c.value, c.label]))

export const KIND_LABEL: Record<ListingKind, string> = {
  agent: 'Agent',
  multi_step: 'Multi-step agent',
  prompt: 'Prompt'
}

/** "email_send" → "email send". */
export function toolLabel(tool: string): string {
  return tool.replaceAll('_', ' ')
}
