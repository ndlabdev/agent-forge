import { GALLERY_CATEGORIES } from '~/utils/gallery'

/** A prompt's category: the Gallery's shelves, and "other" (docs/PROMPT_LIBRARY_PLAN.md §8.7). */
export const PROMPT_CATEGORIES: { value: string, label: string, icon: string }[] = [
  ...GALLERY_CATEGORIES,
  { value: 'other', label: 'Other', icon: 'i-lucide-shapes' }
]

export const PROMPT_CATEGORY_LABEL: Record<string, string> = Object.fromEntries(
  PROMPT_CATEGORIES.map(c => [c.value, c.label]))

/** Icons to pick from (any Lucide icon is accepted; these are offered). */
export const PROMPT_ICONS: { name: string, label: string }[] = [
  { name: 'i-lucide-file-text', label: 'Document' },
  { name: 'i-lucide-scroll-text', label: 'Scroll' },
  { name: 'i-lucide-message-square-text', label: 'Message' },
  { name: 'i-lucide-pen-line', label: 'Pen' },
  { name: 'i-lucide-languages', label: 'Languages' },
  { name: 'i-lucide-search', label: 'Search' },
  { name: 'i-lucide-book-open', label: 'Book' },
  { name: 'i-lucide-graduation-cap', label: 'Teaching' },
  { name: 'i-lucide-life-buoy', label: 'Support' },
  { name: 'i-lucide-headset', label: 'Headset' },
  { name: 'i-lucide-handshake', label: 'Sales' },
  { name: 'i-lucide-mail', label: 'Mail' },
  { name: 'i-lucide-megaphone', label: 'Announcement' },
  { name: 'i-lucide-tag', label: 'Tag' },
  { name: 'i-lucide-chart-bar', label: 'Chart' },
  { name: 'i-lucide-database', label: 'Data' },
  { name: 'i-lucide-code', label: 'Code' },
  { name: 'i-lucide-bug', label: 'Bug' },
  { name: 'i-lucide-shield-check', label: 'Policy' },
  { name: 'i-lucide-scale', label: 'Legal' },
  { name: 'i-lucide-clipboard-list', label: 'Checklist' },
  { name: 'i-lucide-calendar-check', label: 'Calendar' },
  { name: 'i-lucide-settings-2', label: 'Operations' },
  { name: 'i-lucide-sparkles', label: 'Sparkles' }
]

export interface PromptSegment {
  text: string
  /** The variable's name when this segment is a {{placeholder}}. */
  variable?: string
}

const PLACEHOLDER = /\{\{\s*([a-zA-Z_][a-zA-Z0-9_]*)\s*\}\}/g

/** The prompt's text cut into plain text and {{variables}} — the same
 * placeholders the server fills in (services/prompt_render). */
export function promptSegments(content: string): PromptSegment[] {
  const out: PromptSegment[] = []
  let last = 0
  for (const m of content.matchAll(PLACEHOLDER)) {
    const at = m.index ?? 0
    if (at > last) out.push({ text: content.slice(last, at) })
    out.push({ text: m[0], variable: m[1] })
    last = at + m[0].length
  }
  if (last < content.length) out.push({ text: content.slice(last) })
  return out
}

/** Fill {{variables}} in the browser for a preview: one pass, like the server;
 * an empty or missing value shows the placeholder as it is. */
export function fillPrompt(content: string, values: Record<string, string>): string {
  return content.replace(PLACEHOLDER, (whole, name: string) => {
    const v = values[name]
    return v === undefined || v === '' ? whole : v
  })
}
