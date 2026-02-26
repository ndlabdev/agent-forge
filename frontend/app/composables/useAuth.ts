import type { UserOut } from '~/types/user'

type AuthResponse = { status: string; data: { access_token: string; refresh_token: string } }

export function useAuth() {
  const config = useRuntimeConfig()
  const accessToken = useCookie('access_token')
  const user = useState<UserOut | null>('auth-user', () => null)
  const isLoggedIn = computed(() => !!accessToken.value)

  async function login(email: string, password: string): Promise<void> {
    const res = await $fetch<AuthResponse>(
      '/api/v1/auth/login',
      {
        method: 'POST',
        baseURL: config.public.apiBase,
        credentials: 'include',
        body: { email, password }
      }
    )
    accessToken.value = res.data.access_token
    await fetchMe()
  }

  async function register(email: string, password: string, name?: string): Promise<void> {
    const res = await $fetch<AuthResponse>(
      '/api/v1/auth/register',
      {
        method: 'POST',
        baseURL: config.public.apiBase,
        credentials: 'include',
        body: { email, password, name }
      }
    )
    accessToken.value = res.data.access_token
    await fetchMe()
  }

  async function refresh(): Promise<void> {
    try {
      const res = await $fetch<AuthResponse>(
        '/api/v1/auth/refresh',
        {
          method: 'POST',
          baseURL: config.public.apiBase,
          credentials: 'include'
        }
      )
      accessToken.value = res.data.access_token
    } catch {
      logout()
    }
  }

  async function fetchMe(): Promise<void> {
    if (!accessToken.value) return
    const res = await $fetch<{ status: string; data: UserOut }>(
      '/api/v1/users/me',
      {
        baseURL: config.public.apiBase,
        headers: { Authorization: `Bearer ${accessToken.value}` }
      }
    )
    user.value = res.data
  }

  function logout(): void {
    accessToken.value = null
    user.value = null
    navigateTo('/login')
  }

  return { accessToken, user, isLoggedIn, login, register, refresh, fetchMe, logout }
}
