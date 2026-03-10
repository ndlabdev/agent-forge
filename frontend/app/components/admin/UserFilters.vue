<script setup lang="ts">
import {
  ADMIN_USER_TIER_OPTIONS,
  ADMIN_USER_STATUS_OPTIONS,
  ADMIN_USER_ROLE_OPTIONS,
  ADMIN_USER_PROVIDER_OPTIONS
} from '~/utils/constants'

const search = defineModel<string>('search', { default: '' })
const tier = defineModel<string | undefined>('tier')
const status = defineModel<string | undefined>('status')
const role = defineModel<string | undefined>('role')
const provider = defineModel<string | undefined>('provider')

const showAdvanced = ref(false)

const hasActiveFilters = computed(() =>
  !!search.value || !!tier.value || status.value !== undefined || role.value !== undefined || !!provider.value
)

function clearFilters() {
  search.value = ''
  tier.value = undefined
  status.value = undefined
  role.value = undefined
  provider.value = undefined
}
</script>

<template>
  <div class="rounded-xl border border-default bg-default p-4 space-y-3">
    <div class="flex items-center gap-3 flex-wrap">
      <UInput
        v-model="search"
        icon="i-lucide-search"
        placeholder="Search by email or name..."
        class="flex-1 min-w-56"
      />
      <USelect
        :model-value="tier"
        :items="ADMIN_USER_TIER_OPTIONS"
        value-key="value"
        placeholder="Tier"
        class="w-36"
        @update:model-value="tier = $event"
      />
      <USelect
        :model-value="status"
        :items="ADMIN_USER_STATUS_OPTIONS"
        value-key="value"
        placeholder="Status"
        class="w-36"
        @update:model-value="status = $event"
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
        variant="ghost"
        color="error"
        size="sm"
        @click="clearFilters"
      />
    </div>

    <div
      v-if="showAdvanced"
      class="flex items-center gap-3 flex-wrap pt-2 border-t border-default"
    >
      <USelect
        :model-value="role"
        :items="ADMIN_USER_ROLE_OPTIONS"
        value-key="value"
        placeholder="Role"
        class="w-36"
        @update:model-value="role = $event"
      />
      <USelect
        :model-value="provider"
        :items="ADMIN_USER_PROVIDER_OPTIONS"
        value-key="value"
        placeholder="Provider"
        class="w-36"
        @update:model-value="provider = $event"
      />
    </div>
  </div>
</template>
