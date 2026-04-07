<script setup lang="ts">
import { useAdminPlatformKeyDetailQuery } from '~/queries/useAdmin'

const props = defineProps<{
  open: boolean
  keyId: string | null
}>()

defineEmits<{
  close: []
}>()

const { data, isLoading } = useAdminPlatformKeyDetailQuery(
  computed(() => props.keyId ?? '')
)
const key = computed(() => data.value?.data)

const infoItems = computed(() => {
  if (!key.value) return []
  return [
    { label: 'Owner', value: key.value.owner_email },
    { label: 'Name', value: key.value.name },
    { label: 'Key Prefix', value: key.value.key_prefix },
    { label: 'Status', value: key.value.is_active ? 'Active' : 'Revoked' },
    { label: 'Requests', value: formatNumber(key.value.request_count) },
    { label: 'Errors', value: formatNumber(key.value.error_count) },
    { label: 'Error Rate', value: key.value.request_count > 0 ? `${((key.value.error_count / key.value.request_count) * 100).toFixed(1)}%` : '-' },
    { label: 'Last Used', value: key.value.last_used_at ? formatDateTimeFull(key.value.last_used_at) : 'Never' },
    { label: 'Expires', value: key.value.expires_at ? formatDateTimeFull(key.value.expires_at) : 'Never' },
    { label: 'Created', value: formatDateTimeFull(key.value.created_at) }
  ]
})
</script>

<template>
  <UModal
    :open="open"
    @close="$emit('close')"
  >
    <template #header>
      <div class="flex items-center gap-2">
        <h3 class="text-base font-semibold truncate">
          {{ key?.name || 'Platform Key Details' }}
        </h3>
        <UBadge
          v-if="key"
          :color="key.is_active ? 'success' : 'error'"
          variant="subtle"
          size="xs"
        >
          {{ key.is_active ? 'Active' : 'Revoked' }}
        </UBadge>
      </div>
    </template>

    <template #body>
      <div
        v-if="isLoading"
        class="space-y-3"
      >
        <USkeleton
          v-for="i in 6"
          :key="i"
          class="h-5 rounded"
        />
      </div>

      <div
        v-else-if="key"
        class="space-y-4"
      >
        <!-- Info grid -->
        <div class="grid grid-cols-2 gap-x-4 gap-y-2">
          <div
            v-for="item in infoItems"
            :key="item.label"
          >
            <p class="text-xs text-muted">
              {{ item.label }}
            </p>
            <p class="text-sm font-medium truncate">
              {{ item.value }}
            </p>
          </div>
        </div>

        <!-- Scopes -->
        <div v-if="key.scopes && key.scopes.length > 0">
          <p class="text-xs text-muted mb-1">
            Scopes ({{ key.scopes.length }})
          </p>
          <div class="flex flex-wrap gap-1.5">
            <UBadge
              v-for="scope in key.scopes"
              :key="scope"
              color="neutral"
              variant="subtle"
              size="xs"
            >
              {{ scope }}
            </UBadge>
          </div>
        </div>
      </div>
    </template>

    <template #footer>
      <div class="flex justify-end">
        <UButton
          color="neutral"
          variant="outline"
          @click="$emit('close')"
        >
          Close
        </UButton>
      </div>
    </template>
  </UModal>
</template>
