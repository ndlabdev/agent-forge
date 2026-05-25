<script setup lang="ts">
interface PromptFilters {
  search?: string
  category?: string
}

defineProps<{ total: number | null }>()
const filters = defineModel<PromptFilters>({ required: true })

const searchInput = ref(filters.value.search ?? '')
const searchDebounce = refDebounced(searchInput, 500)

watch(searchDebounce, (val) => {
  filters.value = { ...filters.value, search: val || undefined }
})

watch(() => filters.value.search, (val) => {
  if (!val) searchInput.value = ''
})

const categoryInput = ref(filters.value.category ?? '')
watch(categoryInput, (val) => {
  filters.value = { ...filters.value, category: val || undefined }
})

const hasFilters = computed(() => !!(filters.value.search || filters.value.category))

function clear() {
  filters.value = {}
  searchInput.value = ''
  categoryInput.value = ''
}
</script>

<template>
  <div class="flex flex-col gap-4">
    <div class="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-[1fr_auto_auto_auto] gap-3 items-center">
      <UInput
        v-model="searchInput"
        placeholder="Search prompts..."
        icon="i-lucide-search"
        class="w-full"
      />

      <UInput
        v-model="categoryInput"
        placeholder="Category"
        icon="i-lucide-tag"
        class="w-full"
      />

      <UButton
        v-if="hasFilters"
        variant="ghost"
        color="neutral"
        size="sm"
        icon="i-lucide-x"
        class="w-fit"
        @click="clear"
      >
        Clear filters
      </UButton>

      <span class="text-sm text-muted sm:ml-auto">
        {{ total ?? 0 }} prompt{{ (total ?? 0) !== 1 ? 's' : '' }}
      </span>
    </div>
  </div>
</template>
