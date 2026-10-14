import Papa from 'papaparse'
import type { AgentDraft, Assertion, AssertionType, EvalCaseDef, EvalSuiteOut } from '~/types/eval'

/**
 * Eval cases in and out of files. The server checks every case again (types,
 * lengths, limits) — this only reads the file into cases, or refuses it.
 */

const MAX_FILE_BYTES = 1_000_000
const MAX_CASES = 50
const TYPES = new Set<AssertionType>([
  'contains', 'not_contains', 'contains_text', 'not_contains_text', 'equals', 'regex', 'judge',
  'retrieves_source', 'cites_source', 'faithfulness'
])

function assertionOf(raw: unknown): Assertion {
  const a = (raw ?? {}) as Record<string, unknown>
  const type = String(a.type ?? '') as AssertionType
  if (!TYPES.has(type)) throw new Error(`Unknown check type: ${type || '(none)'}`)
  return { type, value: String(a.value ?? ''), criteria: String(a.criteria ?? '') }
}

function fromJson(text: string): EvalCaseDef[] {
  let data: unknown
  try {
    data = JSON.parse(text)
  } catch {
    throw new Error('The file is not valid JSON')
  }
  const list = Array.isArray(data) ? data : (data as { cases?: unknown })?.cases
  if (!Array.isArray(list)) throw new Error('Expected a list of cases, or { "cases": [...] }')
  return list.map((raw, i) => {
    const c = (raw ?? {}) as Record<string, unknown>
    const input = String(c.input ?? '').trim()
    const assertions = Array.isArray(c.assertions) ? c.assertions.map(assertionOf) : []
    if (!input || !assertions.length) throw new Error(`Case ${i + 1} needs an input and at least one check`)
    const research = c.research && typeof c.research === 'object' ? c.research as EvalCaseDef['research'] : null
    // Ids belong to the suite they were made in: an imported case gets a new one.
    return { input, assertions, research }
  })
}

function fromCsv(text: string): EvalCaseDef[] {
  const parsed = Papa.parse<Record<string, string>>(text, { header: true, skipEmptyLines: 'greedy' })
  if (parsed.errors.length) throw new Error(`CSV: ${parsed.errors[0]!.message}`)
  const columns = (parsed.meta.fields ?? []).map(f => f.trim().toLowerCase())
  if (!columns.includes('input')) throw new Error('The CSV needs an "input" column (and "contains", "contains_text" or "judge")')
  return parsed.data.map((row, i) => {
    const get = (name: string) => {
      const key = Object.keys(row).find(k => k.trim().toLowerCase() === name)
      return key ? String(row[key] ?? '').trim() : ''
    }
    const assertions: Assertion[] = []
    if (get('contains')) assertions.push({ type: 'contains', value: get('contains'), criteria: '' })
    if (get('contains_text')) assertions.push({ type: 'contains_text', value: get('contains_text'), criteria: '' })
    if (get('judge')) assertions.push({ type: 'judge', value: '', criteria: get('judge') })
    if (!get('input') || !assertions.length) throw new Error(`Row ${i + 2} needs an input and a check`)
    return { input: get('input'), assertions, research: null }
  })
}

export async function casesFromFile(file: File): Promise<EvalCaseDef[]> {
  if (file.size > MAX_FILE_BYTES) throw new Error('The file is larger than 1 MB')
  const text = await file.text()
  const cases = file.name.toLowerCase().endsWith('.csv') ? fromCsv(text) : fromJson(text)
  if (!cases.length) throw new Error('No cases in the file')
  if (cases.length > MAX_CASES) throw new Error(`Up to ${MAX_CASES} cases per suite`)
  return cases
}

/** A suite as a JSON file to download (ids left out: they belong to this suite). */
export function downloadSuite(suite: EvalSuiteOut): void {
  const cases = suite.cases.map(({ id: _id, ...rest }) => rest)
  const blob = new Blob([JSON.stringify({ name: suite.name, description: suite.description, cases }, null, 2)],
    { type: 'application/json' })
  const url = URL.createObjectURL(blob)
  const link = document.createElement('a')
  link.href = url
  link.download = `${suite.name.replace(/[^\w.-]+/g, '_').slice(0, 60) || 'eval-suite'}.json`
  link.click()
  URL.revokeObjectURL(url)
}

/** The settings an eval can test before they are saved, as they are named on screen. */
export const DRAFT_FIELD_LABELS: Record<keyof AgentDraft, string> = {
  system_prompt: 'system prompt',
  model_preference: 'model',
  tools: 'tools',
  max_steps: 'max steps',
  max_budget: 'max budget'
}
