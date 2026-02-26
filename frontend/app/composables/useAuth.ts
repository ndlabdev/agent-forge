import type { UserOut } from '~/types/user'

type AuthResponse = { status: string; data: { access_token: string; refresh_token: string } }
export function useAuth() {
  const { api } = useApi()
  const accessToken = useCookie('access_token')
  const user = useState<UserOut | null>('auth-user', () => null)
  const isLoggedIn = computed(() => !!accessToken.value)

  async function login(email: string, password: string): Promise<void> {
    const res = await api<AuthResponse>('/auth/login', {
      method: 'POST',
      body: { email, password }
    })
    accessToken.value = res.data.access_token
    await fetchMe()
  }

  async function register(email: string, password: string, name?: string): Promise<void> {
    const res = await api<AuthResponse>('/auth/register', {
      method: 'POST',
      body: { email, password, name }
    })
    accessToken.value = res.data.access_token
    await fetchMe()
  }

  async function refresh(): Promise<void> {
    try {
      const res = await api<AuthResponse>('/auth/refresh', {
        method: 'POST'
      })
      accessToken.value = res.data.access_token
    } catch {
      logout()
    }
  }

  async function fetchMe(): Promise<void> {
    if (!accessToken.value) return
    const res: { data: UserOut } = await api('/users/me')
    user.value = res.data
  }

  function logout(): void {
    accessToken.value = null
    user.value = null
    navigateTo('/login')
  }

  return { accessToken, user, isLoggedIn, login, register, refresh, fetchMe, logout }
}
