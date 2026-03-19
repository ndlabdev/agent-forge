<script setup lang="ts">
import type { McpServerOut } from '~/types/mcp-server'

const props = defineProps<{ server: McpServerOut }>()
defineEmits<{ delete: [id: string] }>()

const timeAgo = computed(() => formatTimeAgo(props.server.created_at))

const transportLabel = computed(() => {
  return props.server.transport === 'sse' ? 'SSE' : 'Streamable HTTP'
})

const statusColor = computed(() => {
  if (props.server.last_error) return 'error'
  if (props.server.last_discovered_at) return 'success'
  return 'neutral'
})

const statusText = computed(() => {
  if (props.server.last_error) return 'Error'
  if (props.server.last_discovered_at) return 'Connected'
  return 'Not discovered'
})
</script>

<template>
  <div class="group relative flex flex-col rounded-xl border border-default bg-elevated transition-all hover:shadow-md hover:border-muted">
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
        <div class="flex items-center gap-1.5 mt-1">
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
          <UBadge
            size="xs"
            :color="statusColor"
            variant="subtle"
          >
            {{ statusText }}
          </UBadge>
        </div>
      </div>

      <!-- Actions -->
      <div class="flex items-center gap-0.5 shrink-0 opacity-0 group-hover:opacity-100 transition-opacity">
        <UTooltip
          arrow
          text="Edit"
        >
          <UButton
            :to="`/mcp-servers/${server.id}`"
            icon="i-lucide-pencil"
            size="xs"
            color="neutral"
            variant="ghost"
            aria-label="Edit server"
          />
        </UTooltip>
        <UTooltip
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
      <p class="text-[11px] text-muted font-mono truncate">
        {{ server.url }}
      </p>
    </div>

    <!-- Footer -->
    <div class="flex items-center gap-4 px-4 py-2.5 border-t border-default text-xs text-muted mt-auto">
      <span>{{ server.tool_count }} tool{{ server.tool_count !== 1 ? 's' : '' }}</span>
      <UTooltip
        v-if="server.last_discovered_at"
        arrow
        :text="`Discovered ${formatDateTime(server.last_discovered_at)}`"
      >
        <span class="ml-auto">
          {{ timeAgo }}
        </span>
      </UTooltip>
      <span
        v-else
        class="ml-auto"
      >
        {{ timeAgo }}
      </span>
    </div>
  </div>
</template>
