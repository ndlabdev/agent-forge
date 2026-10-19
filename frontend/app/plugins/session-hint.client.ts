import { setSessionHint } from '~/utils/sessionHint'

// Keeps the signed-in hint (utils/sessionHint) in step with the session: set
// when an access token arrives (sign-in, refresh), cleared when it goes away
// (sign-out). Not on page load: a page that never signs in (the landing page)
// must not clear the hint of someone who is signed in.
export default defineNuxtPlugin(() => {
  const accessToken = useState<string | null>('access-token', () => null)
  watch(accessToken, (token, before) => {
    if (token) setSessionHint(true)
    else if (before) setSessionHint(false)
  })
})
