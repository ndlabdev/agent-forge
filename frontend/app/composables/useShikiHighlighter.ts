import { createHighlighter, type Highlighter } from 'shiki'

// Singleton highlighter shared across all CodeBlock instances.
// Safe as module-level state because this app runs in SPA mode (ssr: false).
let _highlighter: Promise<Highlighter> | null = null

export function getShikiHighlighter(): Promise<Highlighter> {
  if (!_highlighter) {
    _highlighter = createHighlighter({
      themes: ['github-dark'],
      langs: ['json', 'shellscript', 'python', 'js']
    })
  }
  return _highlighter
}
