/** A structured (JSON) answer: shown as plain text, not as Markdown. */
export function isJsonOutput(output: string): boolean {
  return /^[[{]/.test(output.trim())
}

/**
 * An example answer shown under the page's own h2: its Markdown headings move
 * so the highest one becomes `top` (h3) and the rest keep their order — the
 * page keeps one h1 and no level is skipped. Lines inside ``` code blocks are
 * left alone (a Python comment starts with "#" too).
 */
export function demoteHeadings(markdown: string, top = 3): string {
  const lines = markdown.split('\n')
  const inCode: boolean[] = []
  let fence = false
  for (const line of lines) {
    if (/^\s*(```|~~~)/.test(line)) {
      inCode.push(true)
      fence = !fence
    } else {
      inCode.push(fence)
    }
  }
  const levels = lines.flatMap((line, i) => {
    const m = !inCode[i] && /^(#{1,6})\s/.exec(line)
    return m ? [m[1]!.length] : []
  })
  if (!levels.length) return markdown
  const by = Math.max(0, top - Math.min(...levels))
  // …and never more than one level below the heading before it (an answer
  // may open with "### Outline" before its "# Title").
  let previous = top - 1
  return lines.map((line, i) => inCode[i]
    ? line
    : line.replace(/^(#{1,6})(\s)/, (_, hashes: string, space: string) => {
        const level = Math.min(6, hashes.length + by, previous + 1)
        previous = level
        return '#'.repeat(level) + space
      })
  ).join('\n')
}
