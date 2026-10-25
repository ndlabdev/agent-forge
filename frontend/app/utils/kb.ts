/**
 * Knowledge Bases: the words every screen uses for a document's state, why it
 * failed and what to do about it, and the checks a file gets before it is
 * sent (docs/KNOWLEDGE_BASES_UI_PLAN.md §3, §5).
 */
import type { KBDocumentOut, KBErrorCode, KBOut } from '~/types/knowledge-base'

type Color = 'success' | 'warning' | 'error' | 'neutral' | 'info'

/** What can be done about a failed document. */
export type KBFix = 'reprocess' | 'replace'

// backend schemas/knowledge_base.py error_code — and the worker's messages.
export const KB_ERROR: Record<KBErrorCode, { text: string, fix: KBFix }> = {
  file_missing: { text: 'The file is gone — upload it again.', fix: 'replace' },
  temporary: { text: 'The search service was unavailable while it was read. Process it again.', fix: 'reprocess' },
  too_long: { text: 'Too long to read. Split it, or upload a shorter version.', fix: 'replace' },
  unreadable: { text: 'We couldn\'t read this file — it may be damaged.', fix: 'replace' },
  no_text: { text: 'No text found in it — a scan or an image? Upload a version with text.', fix: 'replace' },
  encoding: { text: 'Its text isn\'t UTF-8. Save it as UTF-8 and upload it again.', fix: 'replace' },
  daily_limit: { text: 'Today\'s processing limit for your plan was reached. Process it again tomorrow.', fix: 'reprocess' },
  failed: { text: 'Something went wrong while reading it. Process it again, or upload it again.', fix: 'reprocess' }
}

export function kbError(doc: Pick<KBDocumentOut, 'error_code'>): { text: string, fix: KBFix } {
  return KB_ERROR[doc.error_code ?? 'failed'] ?? KB_ERROR.failed
}

export const KB_DOC_STATUS: Record<string, { label: string, color: Color, icon: string }> = {
  pending: { label: 'Waiting', color: 'neutral', icon: 'i-lucide-clock' },
  processing: { label: 'Processing', color: 'info', icon: 'i-lucide-loader-circle' },
  ready: { label: 'Ready', color: 'success', icon: 'i-lucide-circle-check' },
  error: { label: 'Failed', color: 'error', icon: 'i-lucide-circle-x' },
  stuck: { label: 'Stuck', color: 'warning', icon: 'i-lucide-circle-alert' }
}

export function docStatus(doc: Pick<KBDocumentOut, 'status' | 'stuck'>) {
  return KB_DOC_STATUS[doc.stuck ? 'stuck' : doc.status] ?? { label: doc.status, color: 'neutral' as Color, icon: 'i-lucide-circle' }
}

export const isBusy = (doc: Pick<KBDocumentOut, 'status' | 'stuck'>) =>
  (doc.status === 'pending' || doc.status === 'processing') && !doc.stuck

const plural = (n: number, one: string, many = `${one}s`) => `${n} ${n === 1 ? one : many}`

/** "12 ready · 2 processing · 1 failed" — total_documents counts ready ones only. */
export function kbCounts(kb: Pick<KBOut, 'total_documents' | 'documents_processing' | 'documents_failed'>): string {
  const parts = [`${kb.total_documents} ready`]
  if (kb.documents_processing) parts.push(`${kb.documents_processing} processing`)
  if (kb.documents_failed) parts.push(`${kb.documents_failed} failed`)
  return parts.join(' · ')
}

export const usedBy = (n: number | undefined) => n ? `Used by ${plural(n, 'agent')}` : 'No agent uses it yet'

export const passages = (n: number) => plural(n, 'passage')

// backend schemas/knowledge_base.py
export const KB_EXTENSIONS = ['.pdf', '.docx', '.html', '.htm', '.md', '.txt', '.csv']
export const KB_MAX_MB = 10

const TYPE_LABEL: Record<string, string> = {
  'application/pdf': 'PDF',
  'application/vnd.openxmlformats-officedocument.wordprocessingml.document': 'Word',
  'text/html': 'HTML',
  'text/markdown': 'Markdown',
  'text/plain': 'Text',
  'text/csv': 'CSV'
}
export const docType = (contentType: string) => TYPE_LABEL[contentType] ?? contentType.split('/').pop()?.toUpperCase() ?? '—'

/** Why a file can't be added, before it is sent (the server checks again). */
export function checkFile(file: Pick<File, 'name' | 'size'>): string | null {
  const name = file.name.toLowerCase()
  if (!KB_EXTENSIONS.some(ext => name.endsWith(ext))) return 'Not a file it can read (PDF, Word, HTML, Markdown, text or CSV)'
  if (file.size === 0) return 'The file is empty'
  if (file.size > KB_MAX_MB * 1024 * 1024) return `Over ${KB_MAX_MB} MB`
  return null
}

/** Seconds to wait after a 429, from its Retry-After (an hour at most). */
export function retryAfter(header: string | null | undefined, fallback = 10): number {
  const n = Number(header)
  return Number.isFinite(n) && n > 0 ? Math.min(Math.ceil(n), 3600) : fallback
}

/** A 429 worth waiting out in the queue; longer, the file fails and says when to try. */
export const WAIT_AT_MOST = 60

/** *what*: the hourly limit hit — new files ("Upload"), or processing again ("Processing"). */
export function tryAgainIn(seconds: number, what: 'Upload' | 'Processing' = 'Upload'): string {
  const min = Math.ceil(seconds / 60)
  if (min >= 90) {
    const h = Math.round(min / 60)
    return `${what} limit reached — try again in about ${h} hours`
  }
  return `${what} limit reached — try again in ${min} minute${min === 1 ? '' : 's'}`
}

/** A 429 from the day's passage budget says it best itself (backend KB_DAILY_LIMIT). */
export function limitMessage(err: unknown, what: 'Upload' | 'Processing'): string | null {
  const e = err as { status?: number, statusCode?: number, response?: { headers?: Headers }, data?: { detail?: { code?: string, message?: string } } }
  if ((e.status ?? e.statusCode) !== 429) return null
  if (e.data?.detail?.code === 'KB_DAILY_LIMIT' && e.data.detail.message) return e.data.detail.message
  return tryAgainIn(retryAfter(e.response?.headers?.get('retry-after')), what)
}

/** How well a passage matched, in words. */
export function matchWords(hit: { relevance: number | null, keyword_hit: boolean, named: boolean }): string {
  const parts: string[] = []
  if (hit.relevance != null) parts.push(`relevance ${Math.round(hit.relevance * 100)}%`)
  if (hit.named) parts.push('its document was named')
  if (hit.keyword_hit) parts.push('matched the words')
  else parts.push('matched the meaning')
  return parts.join(' · ')
}

/** Where a cited knowledge passage opens: its KB page, View on that passage
 * (docs/KNOWLEDGE_BASES_UI_PLAN.md §3.6). Web sources and old ones without a
 * document: nowhere. */
export function sourceLink(src: { kb_id?: string | null, doc_id?: string | null, chunk_index?: number | null, url?: string | null }) {
  if (src.url || !src.kb_id || !src.doc_id) return null
  return {
    path: `/knowledge-bases/${src.kb_id}`,
    query: { doc: src.doc_id, ...(src.chunk_index != null ? { at: String(src.chunk_index) } : {}) }
  }
}
