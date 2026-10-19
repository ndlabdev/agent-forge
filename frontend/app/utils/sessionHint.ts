// A hint that this browser is signed in — so the landing page (prerendered,
// it can't ask the server) sends a signed-in visitor straight to the app
// (docs/LANDING_PLAN.md §2.3). It holds nothing secret and never grants
// anything: the app still signs in with its httpOnly refresh cookie, and a
// stale hint only means one hop to /login.
export const SESSION_HINT_COOKIE = 'af_session'

const THIRTY_DAYS = 60 * 60 * 24 * 30

export function setSessionHint(signedIn: boolean): void {
  if (typeof document === 'undefined') return
  const secure = location.protocol === 'https:' ? '; Secure' : ''
  document.cookie = signedIn
    ? `${SESSION_HINT_COOKIE}=1; Path=/; Max-Age=${THIRTY_DAYS}; SameSite=Lax${secure}`
    : `${SESSION_HINT_COOKIE}=; Path=/; Max-Age=0; SameSite=Lax${secure}`
}
