<script setup lang="ts">
import { useAdminMcpServerDetailQuery } from '~/queries/useAdmin'

const props = defineProps<{
  open: boolean
  serverId: string | null
}>()

defineEmits<{
  close: []
}>()

const { data, isLoading } = useAdminMcpServerDetailQuery(
  computed(() => props.serverId ?? '')
)
const server = computed(() => data.value?.data)

const infoItems = computed(() => {
  if (!server.value) return []
  return [
    { label: 'Owner', value: server.value.owner_email },
    { label: 'Transport', value: server.value.transport },
    { label: 'Auth Type', value: server.value.auth_type || 'None' },
    { label: 'Status', value: server.value.is_active ? 'Active' : 'Inactive' },
    { label: 'Tools', value: formatNumber(server.value.tool_count) },
    { label: 'Last Discovered', value: server.value.last_discovered_at ? formatDateTimeFull(server.value.last_discovered_at) : 'Never' },
    { label: 'Created', value: formatDateTimeFull(server.value.created_at) },
    { label: 'Updated', value: server.value.updated_at ? formatDateTimeFull(server.value.updated_at) : '-' }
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
          {{ server?.name || 'MCP Server Details' }}
        </h3>
        <UBadge
          v-if="server"
          :color="server.is_active ? 'success' : 'error'"
          variant="subtle"
          size="xs"
        >
          {{ server.is_active ? 'Active' : 'Inactive' }}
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
        v-else-if="server"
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

        <!-- URL -->
        <div v-if="server.url">
          <p class="text-xs text-muted mb-1">
            URL
          </p>
          <div class="rounded-lg bg-muted/30 p-3 text-sm break-all">
            {{ server.url }}
          </div>
        </div>

        <!-- Last Error -->
        <div v-if="server.last_error">
          <p class="text-xs text-muted mb-1">
            Last Error
          </p>
          <div class="rounded-lg bg-error/10 p-3 text-sm whitespace-pre-wrap break-words max-h-32 overflow-y-auto">
            {{ server.last_error }}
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
