/**
 * Resolve a user's `avatar_url` to a loadable image src.
 *
 * OAuth avatars are absolute provider URLs (Google/GitHub) and are used as-is.
 * Uploaded avatars are stored relative to the API base (`/users/{id}/avatar/...`)
 * and need the API origin prepended.
 */
export function useAvatarUrl() {
  const config = useRuntimeConfig()

  return (url: string | null | undefined): string | undefined => {
    if (!url) return undefined
    if (/^https?:\/\//i.test(url)) return url
    return `${config.public.apiBase}${url}`
  }
}
