import { useAdminRunsQuery } from '~/queries/useAdmin'
import type { RunSortField, SortOrder } from '~/types/admin'

interface Filters {
  search: string
  status: string | undefined
  model: string | undefined
  ownerEmail: string | undefined
  creditsMin: number | undefined
  creditsMax: number | undefined
  createdFrom: string | undefined
  createdTo: string | undefined
}

const INITIAL_FILTERS: Filters = {
  search: '',
  status: undefined,
  model: undefined,
  ownerEmail: undefined,
  creditsMin: undefined,
  creditsMax: undefined,
  createdFrom: undefined,
  createdTo: undefined
}

export function useAdminRunList() {
  // ── Filters ──────────────────────────────────────────────
  const filters = reactive<Filters>({ ...INITIAL_FILTERS })

  const searchDebounced = refDebounced(toRef(filters, 'search'), 400)
  const ownerEmailDebounced = refDebounced(toRef(filters, 'ownerEmail'), 400)

  const hasActiveFilters = computed(() =>
    !!searchDebounced.value
    || filters.status !== undefined
    || !!filters.model
    || !!ownerEmailDebounced.value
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
    by: 'created_at' as RunSortField,
    order: 'desc' as SortOrder
  })

  function handleSort(field: RunSortField) {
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
      searchDebounced, ownerEmailDebounced,
      () => filters.status, () => filters.model,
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
    if (filters.status) p.status = filters.status
    if (filters.model) p.model = filters.model
    if (ownerEmailDebounced.value) p.owner_email = ownerEmailDebounced.value
    if (filters.creditsMin !== undefined) p.credits_min = filters.creditsMin
    if (filters.creditsMax !== undefined) p.credits_max = filters.creditsMax
    if (filters.createdFrom) p.created_from = filters.createdFrom
    if (filters.createdTo) p.created_to = filters.createdTo

    return p
  })

  const { data, isLoading } = useAdminRunsQuery(params)
  const runs = computed(() => data.value?.data ?? [])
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
    runs,
    isLoading
  }
}
