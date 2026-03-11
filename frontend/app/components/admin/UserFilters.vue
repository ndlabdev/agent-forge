<script setup lang="ts">
import {
  ADMIN_USER_TIER_OPTIONS,
  ADMIN_USER_STATUS_OPTIONS,
  ADMIN_USER_ROLE_OPTIONS,
  ADMIN_USER_PROVIDER_OPTIONS,
  ADMIN_USER_VERIFIED_OPTIONS,
  ADMIN_USER_LOGIN_OPTIONS
} from '~/utils/constants'

const search = defineModel<string>('search', { default: '' })
const tier = defineModel<string | undefined>('tier')
const status = defineModel<string | undefined>('status')
const role = defineModel<string | undefined>('role')
const provider = defineModel<string | undefined>('provider')
const verified = defineModel<string | undefined>('verified')
const hasLogin = defineModel<string | undefined>('hasLogin')
const creditsMin = defineModel<number | undefined>('creditsMin')
const creditsMax = defineModel<number | undefined>('creditsMax')
const createdFrom = defineModel<string | undefined>('createdFrom')
const createdTo = defineModel<string | undefined>('createdTo')

const showAdvanced = ref(false)

const hasBasicFilters = computed(() =>
  !!search.value || !!tier.value || status.value !== undefined
)

const hasAdvancedFilters = computed(() =>
  role.value !== undefined
  || !!provider.value
  || verified.value !== undefined
  || hasLogin.value !== undefined
  || creditsMin.value !== undefined
  || creditsMax.value !== undefined
  || !!createdFrom.value
  || !!createdTo.value
)

const hasActiveFilters = computed(() => hasBasicFilters.value || hasAdvancedFilters.value)

function clearFilters() {
  search.value = ''
  tier.value = undefined
  status.value = undefined
  role.value = undefined
  provider.value = undefined
  verified.value = undefined
  hasLogin.value = undefined
  creditsMin.value = undefined
  creditsMax.value = undefined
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
      <!-- Row 1: Role, Provider, Verified, Login -->
      <div class="flex items-center gap-3 flex-wrap">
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
        <USelect
          :model-value="verified"
          :items="ADMIN_USER_VERIFIED_OPTIONS"
          value-key="value"
          placeholder="Verified"
          class="w-36"
          @update:model-value="verified = $event"
        />
        <USelect
          :model-value="hasLogin"
          :items="ADMIN_USER_LOGIN_OPTIONS"
          value-key="value"
          placeholder="Login history"
          class="w-40"
          @update:model-value="hasLogin = $event"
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

      <!-- Row 3: Created date range -->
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
