/**
 * Syncs active tab state with URL hash for persistence across reloads.
 * Reads hash on init, updates hash on tab change.
 */
export function useTabHash(validTabs: Set<string>, defaultTab = 'run') {
  const route = useRoute()
  const router = useRouter()

  const initialTab = route.hash?.slice(1)
  const activeTab = ref(validTabs.has(initialTab) ? initialTab : defaultTab)

  watch(activeTab, (tab) => {
    router.replace({ hash: tab === defaultTab ? '' : `#${tab}` })
  })

  return activeTab
}
