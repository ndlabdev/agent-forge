/**
 * What changed between two texts, line by line — for showing an edit to a
 * prompt. Unchanged stretches are folded so the changes are what is read.
 */
export interface DiffLine {
  kind: 'same' | 'removed' | 'added' | 'fold'
  text: string
}

// Texts are compared line by line with a table of rows × columns; past this
// many cells the two are shown whole, one after the other, instead.
const MAX_CELLS = 4_000_000
// Unchanged lines kept around a change.
const CONTEXT = 2

export function lineDiff(before: string, after: string): DiffLine[] {
  const a = before.split('\n')
  const b = after.split('\n')
  if (a.length * b.length > MAX_CELLS) {
    return [...a.map(text => ({ kind: 'removed' as const, text })), ...b.map(text => ({ kind: 'added' as const, text }))]
  }

  // Longest common subsequence, filled from the end so it can be read forwards.
  const width = b.length + 1
  const table = new Uint32Array((a.length + 1) * width)
  for (let i = a.length - 1; i >= 0; i--) {
    for (let j = b.length - 1; j >= 0; j--) {
      table[i * width + j] = a[i] === b[j]
        ? table[(i + 1) * width + j + 1]! + 1
        : Math.max(table[(i + 1) * width + j]!, table[i * width + j + 1]!)
    }
  }

  const lines: DiffLine[] = []
  let i = 0
  let j = 0
  while (i < a.length && j < b.length) {
    if (a[i] === b[j]) {
      lines.push({ kind: 'same', text: a[i]! })
      i++
      j++
    } else if (table[(i + 1) * width + j]! >= table[i * width + j + 1]!) {
      lines.push({ kind: 'removed', text: a[i++]! })
    } else {
      lines.push({ kind: 'added', text: b[j++]! })
    }
  }
  while (i < a.length) lines.push({ kind: 'removed', text: a[i++]! })
  while (j < b.length) lines.push({ kind: 'added', text: b[j++]! })
  return fold(lines)
}

function fold(lines: DiffLine[]): DiffLine[] {
  const near = lines.map((_, at) =>
    lines.slice(Math.max(0, at - CONTEXT), at + CONTEXT + 1).some(line => line.kind !== 'same'))
  const out: DiffLine[] = []
  let hidden = 0
  lines.forEach((line, at) => {
    if (near[at]) {
      if (hidden) out.push({ kind: 'fold', text: `${hidden} unchanged line${hidden === 1 ? '' : 's'}` })
      hidden = 0
      out.push(line)
    } else {
      hidden++
    }
  })
  if (hidden) out.push({ kind: 'fold', text: `${hidden} unchanged line${hidden === 1 ? '' : 's'}` })
  return out
}
