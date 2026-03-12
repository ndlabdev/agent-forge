import { useAdminToolsQuery } from '~/queries/useAdmin'
import type { ToolSortField, SortOrder } from '~/types/admin'

interface Filters {
  search: string
  category: string | undefined
  status: string | undefined
}

const INITIAL_FILTERS: Filters = {
  search: '',
  category: undefined,
  status: undefined
}

export function useAdminToolList() {
  // ── Filters ──────────────────────────────────────────────
  const filters = reactive<Filters>({ ...INITIAL_FILTERS })

  const searchDebounced = refDebounced(toRef(filters, 'search'), 400)

  const hasActiveFilters = computed(() =>
    !!searchDebounced.value
    || filters.category !== undefined
    || filters.status !== undefined
  )

  function clearFilters() {
    Object.assign(filters, { ...INITIAL_FILTERS })
  }

  // ── Sort ─────────────────────────────────────────────────
  const sort = reactive({
    by: 'category' as ToolSortField,
    order: 'asc' as SortOrder
  })

  function handleSort(field: ToolSortField) {
    if (sort.by === field) {
      sort.order = sort.order === 'asc' ? 'desc' : 'asc'
    } else {
      sort.by = field
      sort.order = 'asc'
    }
  }

  // ── Pagination ───────────────────────────────────────────
  const page = ref(1)
  const pageSize = ref(20)

  watch(
    [
      searchDebounced,
      () => filters.category, () => filters.status,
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
    if (filters.category) p.category = filters.category
    if (filters.status !== undefined) p.is_active = filters.status === 'active'

    return p
  })

  const { data, isLoading } = useAdminToolsQuery(params)
  const tools = computed(() => data.value?.data ?? [])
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
    tools,
    isLoading
  }
}
