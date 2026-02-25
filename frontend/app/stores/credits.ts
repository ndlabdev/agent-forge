export const useCreditsStore = defineStore('credits', () => {
  const auth = useAuthStore()
  const balance = computed(() => auth.user?.credits ?? 0)

  async function refresh(): Promise<void> {
    await auth.fetchMe()
  }

  return { balance, refresh }
})
