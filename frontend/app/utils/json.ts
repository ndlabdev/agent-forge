/** The text as a JSON object when it is exactly one (a structured-output answer), else null. */
export function asJsonObject(text: string | null | undefined): Record<string, unknown> | null {
  const t = (text ?? '').trim()
  if (!t.startsWith('{') || !t.endsWith('}') || t.length > 500_000) return null
  try {
    const value = JSON.parse(t)
    return value && typeof value === 'object' && !Array.isArray(value) ? value : null
  } catch {
    return null
  }
}
