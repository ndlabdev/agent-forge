<script setup lang="ts">
import {
  ADMIN_TOOL_STATUS_OPTIONS,
  ADMIN_TOOL_CATEGORY_OPTIONS
} from '~/utils/constants'

const search = defineModel<string>('search', { default: '' })
const category = defineModel<string | undefined>('category')
const status = defineModel<string | undefined>('status')

const hasActiveFilters = computed(() =>
  !!search.value || category.value !== undefined || status.value !== undefined
)

function clearFilters() {
  search.value = ''
  category.value = undefined
  status.value = undefined
}
</script>

<template>
  <div class="rounded-xl border border-default bg-default p-4">
    <div class="flex items-center gap-3 flex-wrap">
      <UInput
        v-model="search"
        icon="i-lucide-search"
        placeholder="Search by name..."
        class="flex-1 min-w-56"
      />
      <USelect
        :model-value="category"
        :items="ADMIN_TOOL_CATEGORY_OPTIONS"
        value-key="value"
        placeholder="Category"
        class="w-44"
        @update:model-value="category = $event"
      />
      <USelect
        :model-value="status"
        :items="ADMIN_TOOL_STATUS_OPTIONS"
        value-key="value"
        placeholder="Status"
        class="w-36"
        @update:model-value="status = $event"
      />

      <UButton
        v-if="hasActiveFilters"
        icon="i-lucide-x"
        label="Clear"
        variant="ghost"
        color="error"
        size="sm"
        @click="clearFilters"
      />
    </div>
  </div>
</template>
