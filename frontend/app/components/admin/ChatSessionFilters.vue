<script setup lang="ts">
const search = defineModel<string>('search', { default: '' })
const ownerEmail = defineModel<string | undefined>('ownerEmail')
const agentId = defineModel<string | undefined>('agentId')
const createdFrom = defineModel<string | undefined>('createdFrom')
const createdTo = defineModel<string | undefined>('createdTo')

const showAdvanced = ref(false)

const hasBasicFilters = computed(() =>
  !!search.value || !!ownerEmail.value
)

const hasAdvancedFilters = computed(() =>
  !!agentId.value || !!createdFrom.value || !!createdTo.value
)

const hasActiveFilters = computed(() => hasBasicFilters.value || hasAdvancedFilters.value)

function clearFilters() {
  search.value = ''
  ownerEmail.value = undefined
  agentId.value = undefined
  createdFrom.value = undefined
  createdTo.value = undefined
}
</script>

<template>
  <div class="rounded-xl border border-default bg-default p-4 space-y-3">
    <!-- Primary filters -->
    <div class="flex items-center gap-3 flex-wrap">
      <UInput
        v-model="search"
        icon="i-lucide-search"
        placeholder="Search by title or owner email..."
        class="flex-1 min-w-56"
      />
      <UInput
        :model-value="ownerEmail ?? ''"
        icon="i-lucide-mail"
        placeholder="Owner email"
        class="w-56"
        @update:model-value="ownerEmail = ($event as string) || undefined"
      />

      <UButton
        :icon="showAdvanced ? 'i-lucide-chevron-up' : 'i-lucide-sliders-horizontal'"
        :label="showAdvanced ? 'Less' : 'More'"
        variant="ghost"
        color="neutral"
        size="sm"
        @click="showAdvanced = !showAdvanced"
      />

      <UButton
        v-if="hasActiveFilters"
        icon="i-lucide-x"
        label="Clear"
        variant="soft"
        color="neutral"
        size="sm"
        @click="clearFilters"
      />
    </div>

    <!-- Advanced filters -->
    <div
      v-if="showAdvanced"
      class="flex items-center gap-3 flex-wrap pt-1 border-t border-default"
    >
      <UInput
        :model-value="agentId ?? ''"
        icon="i-lucide-bot"
        placeholder="Agent ID"
        class="w-72"
        @update:model-value="agentId = ($event as string) || undefined"
      />
      <UInput
        :model-value="createdFrom ?? ''"
        type="date"
        class="w-44"
        @update:model-value="createdFrom = ($event as string) || undefined"
      >
        <template #leading>
          <span class="text-[10px] uppercase tracking-wider text-muted pl-1">From</span>
        </template>
      </UInput>
      <UInput
        :model-value="createdTo ?? ''"
        type="date"
        class="w-44"
        @update:model-value="createdTo = ($event as string) || undefined"
      >
        <template #leading>
          <span class="text-[10px] uppercase tracking-wider text-muted pl-1">To</span>
        </template>
      </UInput>
    </div>
  </div>
</template>
