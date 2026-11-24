/**
 * Run on a list — rules the form and the results share
 * (backend: workers/batch_runner.nothing_found, core/batch_table).
 */

/** Cell values that mean "nothing here". */
const BLANK_CELLS = new Set(['', '-', '–', '—', 'n/a', 'na', 'none', 'null', 'nil', '?'])

/** A cell with nothing the agent could use. */
export function blankCell(value: string | undefined): boolean {
  const text = (value ?? '').trim()
  return text.length < 2 && !/[\p{L}\p{N}]/u.test(text) ? true : BLANK_CELLS.has(text.toLowerCase())
}

function blank(value: unknown): boolean {
  if (value === null || value === undefined) return true
  if (typeof value === 'string') return !value.trim()
  if (Array.isArray(value)) return !value.length
  if (typeof value === 'object') return !Object.keys(value as object).length
  return false
}

/** An answer with nothing in it: every field of a structured answer blank, or no text. */
export function nothingFound(result: string | null | undefined, output: unknown): boolean {
  if (output && typeof output === 'object' && !Array.isArray(output) && Object.keys(output).length) {
    return Object.values(output as Record<string, unknown>).every(blank)
  }
  return !(result ?? '').trim()
}

/** Up to *n* rows to try: the first, then others picked at random. */
export function rowsToTry(count: number, n = 3, random: () => number = Math.random): number[] {
  const picked = count ? [0] : []
  const rest = Array.from({ length: Math.max(0, count - 1) }, (_, i) => i + 1)
  while (picked.length < n && rest.length) {
    picked.push(rest.splice(Math.floor(random() * rest.length), 1)[0]!)
  }
  return picked.sort((a, b) => a - b)
}
