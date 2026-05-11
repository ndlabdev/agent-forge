import { marked } from 'marked'

// Minimal sanitizer for LLM-generated markdown output.
// marked.parse() escapes plain text; this strips dangerous raw HTML the model
// might emit inside fenced HTML blocks or inline tags.
const DANGEROUS_TAG = /<\s*(script|iframe|object|embed|link|meta|style|form)\b[^>]*>[\s\S]*?<\s*\/\s*\1\s*>/gi
const DANGEROUS_SELF_CLOSING = /<\s*(script|iframe|object|embed|link|meta|style|form)\b[^>]*\/?\s*>/gi
const EVENT_HANDLER = /\son\w+\s*=\s*("[^"]*"|'[^']*'|[^\s>]+)/gi
const JAVASCRIPT_URL = /(href|src)\s*=\s*("|')\s*javascript:/gi

marked.setOptions({
  gfm: true,
  breaks: true
})

export function renderMarkdown(source: string): string {
  if (!source) return ''
  // marked v17 returns string synchronously when async option is off (default)
  const html = marked.parse(source) as string
  return html
    .replace(DANGEROUS_TAG, '')
    .replace(DANGEROUS_SELF_CLOSING, '')
    .replace(EVENT_HANDLER, '')
    .replace(JAVASCRIPT_URL, '$1=$2#blocked:')
}
