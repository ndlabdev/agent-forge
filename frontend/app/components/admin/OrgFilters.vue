<script setup lang="ts">
import {
  ADMIN_ORG_STATUS_OPTIONS,
  ADMIN_ORG_TIER_OPTIONS
} from '~/utils/constants'

const search = defineModel<string>('search', { default: '' })
const status = defineModel<string | undefined>('status')
const tier = defineModel<string | undefined>('tier')
const ownerEmail = defineModel<string | undefined>('ownerEmail')
const creditsMin = defineModel<number | undefined>('creditsMin')
const creditsMax = defineModel<number | undefined>('creditsMax')
const membersMin = defineModel<number | undefined>('membersMin')
const membersMax = defineModel<number | undefined>('membersMax')
const createdFrom = defineModel<string | undefined>('createdFrom')
const createdTo = defineModel<string | undefined>('createdTo')

const showAdvanced = ref(false)

const hasBasicFilters = computed(() =>
  !!search.value || status.value !== undefined || tier.value !== undefined
)

const hasAdvancedFilters = computed(() =>
  !!ownerEmail.value
  || creditsMin.value !== undefined
  || creditsMax.value !== undefined
  || membersMin.value !== undefined
  || membersMax.value !== undefined
  || !!createdFrom.value
  || !!createdTo.value
)

const hasActiveFilters = computed(() => hasBasicFilters.value || hasAdvancedFilters.value)

function clearFilters() {
  search.value = ''
  status.value = undefined
  tier.value = undefined
  ownerEmail.value = undefined
  creditsMin.value = undefined
  creditsMax.value = undefined
  membersMin.value = undefined
  membersMax.value = undefined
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
        placeholder="Search by name or slug..."
        class="flex-1 min-w-56"
      />
      <USelect
        :model-value="status"
        :items="ADMIN_ORG_STATUS_OPTIONS"
        value-key="value"
        placeholder="Status"
        class="w-36"
        @update:model-value="status = $event"
      />
      <USelect
        :model-value="tier"
        :items="ADMIN_ORG_TIER_OPTIONS"
        value-key="value"
        placeholder="Tier"
        class="w-36"
        @update:model-value="tier = $event"
      />

      <UButton
        :icon="showAdvanced ? 'i-lucide-chevron-up' : 'i-lucide-sliders-horizontal'"
        :label="showAdvanced ? 'Less' : 'More'"
        variant="ghost"
        color="neutral"
        size="sm"
        @click="showAdvanced = !showAdvanced"
      >
        <template
          v-if="hasAdvancedFilters && !showAdvanced"
          #trailing
        >
          <span class="size-2 rounded-full bg-primary" />
        </template>
      </UButton>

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

    <!-- Advanced filters -->
    <div
      v-if="showAdvanced"
      class="space-y-3 pt-3 border-t border-default"
    >
      <!-- Row 1: Owner email -->
      <div class="flex items-center gap-3 flex-wrap">
        <UInput
          :model-value="ownerEmail"
          icon="i-lucide-mail"
          placeholder="Owner email..."
          class="flex-1 min-w-48"
          @update:model-value="ownerEmail = $event || undefined"
        />
      </div>

      <!-- Row 2: Credits range -->
      <div class="flex items-center gap-3 flex-wrap">
        <span class="text-xs text-muted font-medium w-16">Credits</span>
        <UInput
          :model-value="creditsMin"
          type="number"
          placeholder="Min"
          class="w-28"
          @update:model-value="creditsMin = $event ? Number($event) : undefined"
        />
        <span class="text-xs text-muted">to</span>
        <UInput
          :model-value="creditsMax"
          type="number"
          placeholder="Max"
          class="w-28"
          @update:model-value="creditsMax = $event ? Number($event) : undefined"
        />
      </div>

      <!-- Row 3: Members range -->
      <div class="flex items-center gap-3 flex-wrap">
        <span class="text-xs text-muted font-medium w-16">Members</span>
        <UInput
          :model-value="membersMin"
          type="number"
          placeholder="Min"
          class="w-28"
          @update:model-value="membersMin = $event ? Number($event) : undefined"
        />
        <span class="text-xs text-muted">to</span>
        <UInput
          :model-value="membersMax"
          type="number"
          placeholder="Max"
          class="w-28"
          @update:model-value="membersMax = $event ? Number($event) : undefined"
        />
      </div>

      <!-- Row 4: Created date range -->
      <div class="flex items-center gap-3 flex-wrap">
        <span class="text-xs text-muted font-medium w-16">Created</span>
        <UInput
          :model-value="createdFrom"
          type="date"
          class="w-40"
          @update:model-value="createdFrom = $event || undefined"
        />
        <span class="text-xs text-muted">to</span>
        <UInput
          :model-value="createdTo"
          type="date"
          class="w-40"
          @update:model-value="createdTo = $event || undefined"
        />
      </div>
    </div>
  </div>
</template>
