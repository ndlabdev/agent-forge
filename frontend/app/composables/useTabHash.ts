/**
 * Syncs active tab state with URL hash for persistence across reloads.
 * Reads hash on init, updates hash on tab change, and follows the hash when
 * it changes on its own (a link or address to another tab of the same page,
 * back / forward).
 */
export function useTabHash(validTabs: Set<string>, defaultTab = 'run') {
  const route = useRoute()
  const router = useRouter()

  const fromHash = (hash: string | undefined) => {
    const tab = hash?.slice(1) ?? ''
    return validTabs.has(tab) ? tab : defaultTab
  }
  const activeTab = ref(fromHash(route.hash))

  watch(activeTab, (tab) => {
    router.replace({ hash: tab === defaultTab ? '' : `#${tab}` })
  })
  watch(() => route.hash, (hash) => {
    const tab = fromHash(hash)
    if (tab !== activeTab.value) activeTab.value = tab
  })

  return activeTab
}
