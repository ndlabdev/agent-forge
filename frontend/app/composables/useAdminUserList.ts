import { useAdminUsersQuery } from '~/queries/useAdmin'
import type { UserSortField, SortOrder } from '~/types/admin'

interface Filters {
  search: string
  tier: string | undefined
  status: string | undefined
  role: string | undefined
  provider: string | undefined
}

export function useAdminUserList() {
  // ── Filters ──────────────────────────────────────────────
  const filters = reactive<Filters>({
    search: '',
    tier: undefined,
    status: undefined,
    role: undefined,
    provider: undefined
  })

  const searchDebounced = refDebounced(toRef(filters, 'search'), 400)

  const hasActiveFilters = computed(() =>
    !!searchDebounced.value || !!filters.tier || filters.status !== undefined || filters.role !== undefined || !!filters.provider
  )

  function clearFilters() {
    Object.assign(filters, { search: '', tier: undefined, status: undefined, role: undefined, provider: undefined })
  }

  // ── Sort ─────────────────────────────────────────────────
  const sort = reactive({
    by: 'created_at' as UserSortField,
    order: 'desc' as SortOrder
  })

  function handleSort(field: UserSortField) {
    if (sort.by === field) {
      sort.order = sort.order === 'asc' ? 'desc' : 'asc'
    } else {
      sort.by = field
      sort.order = 'desc'
    }
  }

  // ── Pagination ───────────────────────────────────────────
  const page = ref(1)
  const pageSize = ref(20)

  // Reset page on filter/sort/pageSize change
  watch(
    [searchDebounced, () => filters.tier, () => filters.status, () => filters.role, () => filters.provider, () => sort.by, () => sort.order, pageSize],
    () => { page.value = 1 }
  )

  // ── Query ────────────────────────────────────────────────
  const params = computed(() => {
    const p: Record<string, unknown> = {
      page: page.value,
      limit: pageSize.value,
      sort_by: sort.by,
      sort_order: sort.order
    }

    if (searchDebounced.value) p.search = searchDebounced.value
    if (filters.tier) p.tier = filters.tier
    if (filters.status !== undefined) p.is_active = filters.status === 'active'
    if (filters.role !== undefined) p.is_admin = filters.role === 'admin'
    if (filters.provider) p.oauth_provider = filters.provider

    return p
  })

  const { data, isLoading } = useAdminUsersQuery(params)
  const users = computed(() => data.value?.data ?? [])
  const total = computed(() => data.value?.meta?.total ?? 0)
  const totalPages = computed(() => total.value > 0 ? Math.ceil(total.value / pageSize.value) : 1)
  const rangeStart = computed(() => (page.value - 1) * pageSize.value + 1)
  const rangeEnd = computed(() => Math.min(page.value * pageSize.value, total.value))

  return {
    // Filters
    filters,
    hasActiveFilters,
    clearFilters,
    // Sort
    sort: readonly(sort),
    handleSort,
    // Pagination
    page,
    pageSize,
    total,
    totalPages,
    rangeStart,
    rangeEnd,
    // Data
    users,
    isLoading
  }
}
