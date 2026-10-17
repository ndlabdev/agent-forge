<script setup lang="ts">
import type { McpServerOut } from '~/types/mcp-server'

const props = defineProps<{ server: McpServerOut }>()
defineEmits<{ delete: [id: string] }>()

const timeAgo = computed(() => formatTimeAgo(props.server.created_at))

const transportLabel = computed(() => formatMcpTransport(props.server.transport))

const statusConfig = computed(() => {
  if (!props.server.is_active) return { color: 'neutral' as const, text: 'Inactive', dot: 'bg-gray-400 dark:bg-gray-500' }
  if (props.server.last_error) return { color: 'error' as const, text: 'Error', dot: 'bg-error-500' }
  if (props.server.last_discovered_at) return { color: 'success' as const, text: 'Connected', dot: 'bg-success-500' }
  return { color: 'neutral' as const, text: 'Not discovered', dot: 'bg-gray-400 dark:bg-gray-500' }
})
</script>

<template>
  <div
    class="group relative flex flex-col rounded-xl border border-gray-200 dark:border-gray-800 bg-white dark:bg-gray-900 transition-all hover:shadow-md hover:border-gray-300 dark:hover:border-gray-700"
    :class="{ 'opacity-50': !server.is_active }"
  >
    <!-- Header -->
    <div class="flex items-start gap-3 p-4 pb-3">
      <div class="flex items-center justify-center w-9 h-9 rounded-lg bg-primary-50 dark:bg-primary-950 shrink-0">
        <UIcon
          name="i-lucide-server"
          class="w-4.5 h-4.5 text-primary"
        />
      </div>

      <div class="flex-1 min-w-0">
        <NuxtLink
          :to="`/mcp-servers/${server.id}`"
          class="text-sm font-semibold truncate block hover:text-primary transition-colors"
        >
          {{ server.name }}
        </NuxtLink>
        <div class="flex items-center gap-1.5 mt-1 flex-wrap">
          <UBadge
            size="xs"
            color="neutral"
            variant="subtle"
          >
            {{ transportLabel }}
          </UBadge>
          <UBadge
            v-if="server.org_id"
            size="xs"
            color="warning"
            variant="subtle"
          >
            Organization
          </UBadge>
          <UBadge
            v-if="server.has_auth"
            size="xs"
            color="info"
            variant="subtle"
          >
            Auth
          </UBadge>
        </div>
      </div>

      <!-- Actions -->
      <div class="flex items-center gap-0.5 shrink-0 opacity-0 group-hover:opacity-100 transition-opacity">
        <UTooltip
          arrow
          :text="server.can_manage ? 'Edit' : 'View — only the organization\'s owner or an admin can change it'"
        >
          <UButton
            :to="`/mcp-servers/${server.id}`"
            :icon="server.can_manage ? 'i-lucide-pencil' : 'i-lucide-eye'"
            size="xs"
            color="neutral"
            variant="ghost"
            :aria-label="server.can_manage ? 'Edit server' : 'View server'"
          />
        </UTooltip>
        <UTooltip
          v-if="server.can_manage"
          arrow
          text="Delete"
        >
          <UButton
            icon="i-lucide-trash-2"
            size="xs"
            color="error"
            variant="ghost"
            aria-label="Delete server"
            @click="$emit('delete', server.id)"
          />
        </UTooltip>
      </div>
    </div>

    <!-- URL -->
    <div class="px-4 pb-3">
      <p class="text-[11px] text-muted truncate">
        {{ server.url }}
      </p>
    </div>

    <!-- Footer -->
    <div class="flex items-center gap-4 px-4 py-2.5 border-t border-gray-100 dark:border-gray-800 text-xs text-muted mt-auto">
      <!-- Status dot -->
      <span class="flex items-center gap-1.5">
        <span
          class="w-2 h-2 rounded-full shrink-0"
          :class="statusConfig.dot"
        />
        {{ statusConfig.text }}
      </span>
      <UTooltip
        arrow
        text="Discovered tools"
      >
        <span class="flex items-center gap-1">
          <UIcon
            name="i-lucide-wrench"
            class="w-3.5 h-3.5"
          />
          {{ server.tool_count }}
        </span>
      </UTooltip>
      <UTooltip
        arrow
        :text="server.last_discovered_at ? `Discovered ${formatDateTime(server.last_discovered_at)}` : formatDateTime(server.created_at)"
      >
        <span class="ml-auto">
          {{ timeAgo }}
        </span>
      </UTooltip>
    </div>
  </div>
</template>
