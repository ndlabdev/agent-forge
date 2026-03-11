import { useAdminUsersQuery, useAdminOrgsQuery } from '~/queries/useAdmin'

export function useAdminTargetSearch(targetType: Ref<'user' | 'org'>) {
  const searchQuery = ref('')
  const debouncedSearch = refDebounced(searchQuery, 300)

  const searchParams = computed(() => ({
    search: debouncedSearch.value,
    limit: 10
  }))

  const isUserMode = computed(() => targetType.value === 'user')

  const { data: usersData, isFetching: usersFetching } = useAdminUsersQuery(
    searchParams,
    { enabled: isUserMode }
  )

  const { data: orgsData, isFetching: orgsFetching } = useAdminOrgsQuery(
    searchParams,
    { enabled: computed(() => !isUserMode.value) }
  )

  const options = computed(() => {
    if (isUserMode.value) {
      return (usersData.value?.data ?? []).map(u => ({
        label: u.email + (u.name ? ` (${u.name})` : ''),
        value: u.id,
        suffix: `${u.credits} credits`
      }))
    }
    return (orgsData.value?.data ?? []).map(o => ({
      label: o.name,
      value: o.id,
      suffix: `${o.credits} credits`
    }))
  })

  const isSearching = computed(() =>
    isUserMode.value ? usersFetching.value : orgsFetching.value
  )

  function getSelectedLabel(targetId: string) {
    return options.value.find(o => o.value === targetId)?.label ?? ''
  }

  return {
    searchQuery,
    options,
    isSearching,
    getSelectedLabel
  }
}
