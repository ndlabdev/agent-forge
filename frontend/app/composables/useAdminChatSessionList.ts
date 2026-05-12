import type { ChatSessionSortField, SortOrder } from '~/types/admin'

interface Filters {
  search: string
  ownerEmail: string | undefined
  agentId: string | undefined
  createdFrom: string | undefined
  createdTo: string | undefined
}

const INITIAL_FILTERS: Filters = {
  search: '',
  ownerEmail: undefined,
  agentId: undefined,
  createdFrom: undefined,
  createdTo: undefined
}

export function useAdminChatSessionList() {
  // ── Filters ──────────────────────────────────────────────
  const filters = reactive<Filters>({ ...INITIAL_FILTERS })

  const searchDebounced = refDebounced(toRef(filters, 'search'), 400)
  const ownerEmailDebounced = refDebounced(toRef(filters, 'ownerEmail'), 400)

  const hasActiveFilters = computed(() =>
    !!searchDebounced.value
    || !!ownerEmailDebounced.value
    || !!filters.agentId
    || !!filters.createdFrom
    || !!filters.createdTo
  )

  function clearFilters() {
    Object.assign(filters, { ...INITIAL_FILTERS })
  }

  // ── Sort ─────────────────────────────────────────────────
  const sort = reactive({
    by: 'updated_at' as ChatSessionSortField,
    order: 'desc' as SortOrder
  })

  function handleSort(field: ChatSessionSortField) {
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
      () => filters.agentId, () => filters.createdFrom, () => filters.createdTo,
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
    if (ownerEmailDebounced.value) p.owner_email = ownerEmailDebounced.value
    if (filters.agentId) p.agent_id = filters.agentId
    if (filters.createdFrom) p.created_from = filters.createdFrom
    if (filters.createdTo) p.created_to = filters.createdTo

    return p
  })

  const { data, isLoading } = useAdminChatSessionsQuery(params)
  const sessions = computed(() => data.value?.data ?? [])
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
    sessions,
    isLoading
  }
}
