// Inline knowledge citations: the backend asks the model to cite passages as
// [S1] or [S1, S3]. Rendered raw they read as stray text — and MDC treats
// [S1] as its span syntax, dropping the brackets — so they are turned into
// small badges. Fenced code blocks are left untouched.

const MARKER = /\[(S\d{1,4}(?:\s*,\s*S\d{1,4})*)\]/g

function mapOutsideCode(text: string, fn: (prose: string) => string): string {
  return text
    .split(/(```[\s\S]*?(?:```|$))/)
    .map((part, i) => (i % 2 === 1 ? part : fn(part)))
    .join('')
}

function ids(group: string): string[] {
  return group.split(',').map(id => id.trim())
}

/** For MDC: `[S1, S3]` → `[S1]{.citation}[S3]{.citation}` (MDC span + class). */
export function citationsToMdc(text: string): string {
  if (!text) return text
  return mapOutsideCode(text, prose =>
    prose.replace(MARKER, (_m, group: string) => ids(group).map(id => `[${id}]{.citation}`).join(''))
  )
}

/** For marked + DOMPurify: `[S1]` → `<span class="citation">S1</span>`. */
export function citationsToHtml(text: string): string {
  if (!text) return text
  return mapOutsideCode(text, prose =>
    prose.replace(MARKER, (_m, group: string) => ids(group).map(id => `<span class="citation">${id}</span>`).join(''))
  )
}
