interface Filters {
  status: string | undefined
  ownerEmail: string | undefined
}

const INITIAL_FILTERS: Filters = {
  status: undefined,
  ownerEmail: undefined
}

export function useAdminWorkflowRunList() {
  const filters = reactive<Filters>({ ...INITIAL_FILTERS })
  const ownerEmailDebounced = refDebounced(toRef(filters, 'ownerEmail'), 400)

  const hasActiveFilters = computed(() =>
    filters.status !== undefined || !!ownerEmailDebounced.value
  )

  function clearFilters() {
    Object.assign(filters, { ...INITIAL_FILTERS })
  }

  const sort = reactive({ by: 'created_at' as string, order: 'desc' as 'asc' | 'desc' })

  function handleSort(field: string) {
    if (sort.by === field) {
      sort.order = sort.order === 'asc' ? 'desc' : 'asc'
    } else {
      sort.by = field
      sort.order = 'desc'
    }
  }

  const page = ref(1)
  const pageSize = ref(20)

  watch(
    [ownerEmailDebounced, () => filters.status, () => sort.by, () => sort.order, pageSize],
    () => { page.value = 1 }
  )

  const params = computed(() => {
    const p: Record<string, unknown> = {
      page: page.value,
      limit: pageSize.value,
      sort_by: sort.by,
      sort_order: sort.order
    }
    if (filters.status !== undefined) p.status = filters.status
    if (ownerEmailDebounced.value) p.owner_email = ownerEmailDebounced.value
    return p
  })

  const { data, isLoading } = useAdminWorkflowRunsQuery(params)
  const items = computed(() => data.value?.data ?? [])
  const total = computed(() => data.value?.meta?.total ?? 0)
  const totalPages = computed(() => total.value > 0 ? Math.ceil(total.value / pageSize.value) : 1)

  return {
    filters, hasActiveFilters, clearFilters,
    sort: readonly(sort), handleSort,
    page, pageSize, total, totalPages,
    items, isLoading
  }
}
