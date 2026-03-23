interface Filters {
  search: string
  isActive: string | undefined
  ownerEmail: string | undefined
}

const INITIAL_FILTERS: Filters = {
  search: '',
  isActive: undefined,
  ownerEmail: undefined
}

export function useAdminCustomToolList() {
  // ── Filters ──────────────────────────────────────────────
  const filters = reactive<Filters>({ ...INITIAL_FILTERS })

  const searchDebounced = refDebounced(toRef(filters, 'search'), 400)
  const ownerEmailDebounced = refDebounced(toRef(filters, 'ownerEmail'), 400)

  const hasActiveFilters = computed(() =>
    !!searchDebounced.value
    || filters.isActive !== undefined
    || !!ownerEmailDebounced.value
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
      searchDebounced, ownerEmailDebounced,
      () => filters.isActive,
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
    if (filters.isActive !== undefined) p.is_active = filters.isActive === 'active'
    if (ownerEmailDebounced.value) p.owner_email = ownerEmailDebounced.value

    return p
  })

  const { data, isLoading } = useAdminCustomToolsQuery(params)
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
