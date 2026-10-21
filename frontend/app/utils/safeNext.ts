/**
 * Where to go after signing in: the `next` query when it's a path of this
 * app ("/gallery/x"), else the dashboard — never another site ("//evil",
 * "https://…", "/\\evil"), so a link can't send someone away after login.
 */
export function safeNext(next: unknown, fallback = '/dashboard'): string {
  if (typeof next !== 'string' || next.length > 500) return fallback
  if (!next.startsWith('/') || next.startsWith('//') || next.startsWith('/\\')) return fallback
  if (/[\s\\]/.test(next)) return fallback
  return next
}
