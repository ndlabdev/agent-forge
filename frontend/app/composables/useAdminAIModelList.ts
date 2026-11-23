interface Filters {
  search: string
  provider: string | undefined
  isActive: string | undefined
}

// Opens on the models in use: the catalog poll adds every new provider model
// unpriced and off, dozens of them, kept under "Needs pricing".
const INITIAL_FILTERS: Filters = {
  search: '',
  provider: undefined,
  isActive: 'in_use'
}

/** What each status shows (the API's is_active / needs_pricing). */
const STATUS_PARAMS: Record<string, Record<string, boolean>> = {
  in_use: { is_active: true, needs_pricing: false },
  needs_pricing: { needs_pricing: true },
  off: { is_active: false, needs_pricing: false }
}

export function useAdminAIModelList() {
  // ── Filters ──────────────────────────────────────────────
  const filters = reactive<Filters>({ ...INITIAL_FILTERS })

  const searchDebounced = refDebounced(toRef(filters, 'search'), 400)

  const hasActiveFilters = computed(() =>
    !!searchDebounced.value
    || filters.provider !== undefined
    || filters.isActive !== INITIAL_FILTERS.isActive
  )

  function clearFilters() {
    Object.assign(filters, { ...INITIAL_FILTERS })
  }

  // ── Sort ─────────────────────────────────────────────────
  const sort = reactive({
    by: 'created_at' as string,
    order: 'desc' as 'asc' | 'desc'
  })

  function handleSort(field: string) {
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

  watch(
    [
      searchDebounced,
      () => filters.provider, () => filters.isActive,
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
    if (filters.provider !== undefined) p.provider = filters.provider
    if (filters.isActive !== undefined) Object.assign(p, STATUS_PARAMS[filters.isActive])

    return p
  })

  const { data, isLoading } = useAdminAIModelsQuery(params)
  const items = computed(() => data.value?.data ?? [])
  const total = computed(() => data.value?.meta?.total ?? 0)
  const totalPages = computed(() => total.value > 0 ? Math.ceil(total.value / pageSize.value) : 1)
  const rangeStart = computed(() => (page.value - 1) * pageSize.value + 1)
  const rangeEnd = computed(() => Math.min(page.value * pageSize.value, total.value))

  return {
    filters,
    hasActiveFilters,
    clearFilters,
    sort: readonly(sort),
    handleSort,
    page,
    pageSize,
    total,
    totalPages,
    rangeStart,
    rangeEnd,
    items,
    isLoading
  }
}
