<script setup lang="ts">
import type { KBFilters } from '~/types/knowledge-base'

defineProps<{ total: number }>()

const filters = defineModel<KBFilters>({ required: true })

const searchInput = ref(filters.value.search ?? '')
const searchDebounce = refDebounced(searchInput, 500)

watch(searchDebounce, (val) => {
  filters.value = { ...filters.value, search: val || undefined }
})

watch(() => filters.value.search, (val) => {
  if (!val) searchInput.value = ''
})

const sortOptions = [
  { label: 'Newest first', value: 'created_at' },
  { label: 'Name', value: 'name' },
  { label: 'Most documents', value: 'total_documents' },
  { label: 'Largest size', value: 'total_size_bytes' }
]

const docFilterOptions = [
  { label: 'All KBs', value: 'all' },
  { label: 'With documents', value: 'yes' },
  { label: 'Empty KBs', value: 'no' }
]

const docFilterValue = computed(() => {
  if (filters.value.has_documents === true) return 'yes'
  if (filters.value.has_documents === false) return 'no'
  return 'all'
})

const hasFilters = computed(() =>
  !!(filters.value.search || filters.value.sort || filters.value.order || filters.value.has_documents != null)
)

function updateSort(val: string | undefined) {
  filters.value = { ...filters.value, sort: (val as KBFilters['sort']) || undefined }
}

function updateDocFilter(val: string | undefined) {
  const has_documents = val === 'yes' ? true : val === 'no' ? false : undefined
  filters.value = { ...filters.value, has_documents }
}

function toggleOrder() {
  const order = filters.value.order === 'asc' ? 'desc' : 'asc'
  filters.value = { ...filters.value, order }
}

function clear() {
  filters.value = {}
  searchInput.value = ''
}
</script>

<template>
  <div class="flex flex-wrap items-center gap-3">
    <UInput
      v-model="searchInput"
      placeholder="Search knowledge bases..."
      icon="i-lucide-search"
      class="w-full sm:w-64"
    />

    <USelect
      :model-value="filters.sort"
      :items="sortOptions"
      value-key="value"
      label-key="label"
      placeholder="Sort by"
      icon="i-lucide-arrow-up-down"
      class="w-full sm:w-48"
      @update:model-value="updateSort"
    />

    <UButton
      :icon="filters.order === 'asc' ? 'i-lucide-arrow-up-a-z' : 'i-lucide-arrow-down-z-a'"
      variant="outline"
      color="neutral"
      @click="toggleOrder"
    />

    <USelect
      :model-value="docFilterValue"
      :items="docFilterOptions"
      value-key="value"
      label-key="label"
      icon="i-lucide-file-text"
      class="w-full sm:w-48"
      @update:model-value="updateDocFilter"
    />

    <UButton
      v-if="hasFilters"
      variant="ghost"
      color="neutral"
      size="sm"
      icon="i-lucide-x"
      @click="clear"
    >
      Clear
    </UButton>

    <span class="text-sm text-muted ml-auto">
      {{ total }} KB{{ total !== 1 ? 's' : '' }}
    </span>
  </div>
</template>
