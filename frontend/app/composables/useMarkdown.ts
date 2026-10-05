import DOMPurify from 'isomorphic-dompurify'
import { marked } from 'marked'

// Allowlist-based sanitization for LLM-generated HTML — see PRODUCTION_AUDIT CRIT-SEC-2.
// Previous implementation was a regex blacklist that missed SVG event handlers,
// mutation XSS, data: URLs, base tags, formaction, and many other vectors.

marked.setOptions({
  gfm: true,
  breaks: true
})

const ALLOWED_TAGS = [
  'p', 'br', 'span', 'div',
  'strong', 'b', 'em', 'i', 'u', 's', 'del', 'ins', 'mark',
  'a',
  'ul', 'ol', 'li',
  'h1', 'h2', 'h3', 'h4', 'h5', 'h6',
  'blockquote',
  'code', 'pre',
  'table', 'thead', 'tbody', 'tr', 'th', 'td',
  'hr',
  'img',
  'sup', 'sub'
]

const ALLOWED_ATTR = ['href', 'title', 'alt', 'src', 'class', 'target', 'rel', 'align']

/** `images: false` drops <img> — for agent-made artifacts, where a remote
 * image URL could carry conversation data out (a tracking beacon). */
export function renderMarkdown(source: string, opts: { images?: boolean } = {}): string {
  if (!source) return ''
  const rawHtml = marked.parse(source) as string
  return DOMPurify.sanitize(rawHtml, {
    ALLOWED_TAGS: opts.images === false ? ALLOWED_TAGS.filter(t => t !== 'img') : ALLOWED_TAGS,
    ALLOWED_ATTR,
    ALLOWED_URI_REGEXP: /^(?:https?:|mailto:|tel:|#)/i,
    FORBID_TAGS: ['script', 'style', 'iframe', 'object', 'embed', 'link', 'meta', 'form', 'svg', 'math',
      ...(opts.images === false ? ['img'] : [])],
    FORBID_ATTR: ['style', 'onerror', 'onload', 'onclick', 'onmouseover', 'formaction', 'action'],
    KEEP_CONTENT: true
    // No USE_PROFILES: a profile replaces ALLOWED_TAGS / ALLOWED_ATTR with the whole
    // HTML set (video, audio, input…), which silently disabled the allowlist above.
  })
}
