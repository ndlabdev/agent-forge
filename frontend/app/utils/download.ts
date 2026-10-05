/**
 * Trigger a browser file download from in-memory data.
 */
export function downloadBlob(blob: Blob, filename: string): void {
  const url = URL.createObjectURL(blob)
  const a = document.createElement('a')
  document.body.appendChild(a)
  a.href = url
  a.download = filename
  a.click()
  a.remove()
  URL.revokeObjectURL(url)
}

export function downloadJson(data: unknown, filename: string): void {
  const blob = new Blob([JSON.stringify(data, null, 2)], { type: 'application/json' })
  downloadBlob(blob, filename)
}

/** CSV text with a header row. Cells that a spreadsheet would read as a
 * formula (=, +, -, @, tab, CR) are prefixed with ' — the content comes from
 * an AI agent, so a cell like =HYPERLINK(...) must stay text. Real negative
 * numbers are left alone. */
export function toCsv(header: string[], rows: (string | number)[][]): string {
  const cell = (v: string | number) => {
    let s = String(v ?? '')
    if (/^[=+\-@\t\r]/.test(s) && !/^-?\d+([.,]\d+)?%?$/.test(s)) s = `'${s}`
    return /[",\n\r]/.test(s) ? `"${s.replace(/"/g, '""')}"` : s
  }
  return [header, ...rows].map(r => r.map(cell).join(',')).join('\r\n')
}

export function downloadText(text: string, filename: string, type = 'text/plain'): void {
  // BOM so Excel reads UTF-8 (Vietnamese) correctly
  const bom = type === 'text/csv' ? '﻿' : ''
  downloadBlob(new Blob([bom + text], { type: `${type};charset=utf-8` }), filename)
}
