import { useAdminUsersQuery } from '~/queries/useAdmin'
import type { UserSortField, SortOrder } from '~/types/admin'

interface Filters {
  search: string
  tier: string | undefined
  status: string | undefined
  role: string | undefined
  provider: string | undefined
  verified: string | undefined
  hasLogin: string | undefined
  creditsMin: number | undefined
  creditsMax: number | undefined
  createdFrom: string | undefined
  createdTo: string | undefined
}

const INITIAL_FILTERS: Filters = {
  search: '',
  tier: undefined,
  status: undefined,
  role: undefined,
  provider: undefined,
  verified: undefined,
  hasLogin: undefined,
  creditsMin: undefined,
  creditsMax: undefined,
  createdFrom: undefined,
  createdTo: undefined
}

export function useAdminUserList() {
  // ── Filters ──────────────────────────────────────────────
  const filters = reactive<Filters>({ ...INITIAL_FILTERS })

  const searchDebounced = refDebounced(toRef(filters, 'search'), 400)

  const hasActiveFilters = computed(() =>
    !!searchDebounced.value
    || !!filters.tier
    || filters.status !== undefined
    || filters.role !== undefined
    || !!filters.provider
    || filters.verified !== undefined
    || filters.hasLogin !== undefined
    || filters.creditsMin !== undefined
    || filters.creditsMax !== undefined
    || !!filters.createdFrom
    || !!filters.createdTo
  )

  function clearFilters() {
    Object.assign(filters, { ...INITIAL_FILTERS })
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
    [
      searchDebounced,
      () => filters.tier, () => filters.status, () => filters.role, () => filters.provider,
      () => filters.verified, () => filters.hasLogin,
      () => filters.creditsMin, () => filters.creditsMax,
      () => filters.createdFrom, () => filters.createdTo,
      () => sort.by, () => sort.order,
      pageSize
    ],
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
    if (filters.verified !== undefined) p.is_verified = filters.verified === 'verified'
    if (filters.hasLogin !== undefined) p.has_login = filters.hasLogin === 'yes'
    if (filters.creditsMin !== undefined) p.credits_min = filters.creditsMin
    if (filters.creditsMax !== undefined) p.credits_max = filters.creditsMax
    if (filters.createdFrom) p.created_from = filters.createdFrom
    if (filters.createdTo) p.created_to = filters.createdTo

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
