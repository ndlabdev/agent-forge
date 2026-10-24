<script setup lang="ts">
import type { McpServerOut } from '~/types/mcp-server'
import { mcpStatusLine, mcpStatusOf } from '~/utils/mcp'

/** A server in the list (docs/MCP_SERVERS_PLAN.md §8.2): its state in words,
 * whose it is, its tools, and the next thing to do when there is one. */
const props = defineProps<{ server: McpServerOut, orgName?: string | null }>()

const status = computed(() => mcpStatusOf(props.server))
const line = computed(() => mcpStatusLine(props.server))
const to = computed(() => `/mcp-servers/${props.server.id}`)

const action = computed(() => {
  if (!props.server.can_manage) return null
  if (status.value === 'needs_sign_in') return { label: 'Sign in', to: `${to.value}#connection` }
  if (status.value === 'tools_changed') return { label: 'Review', to: `${to.value}#tools` }
  if (status.value === 'error') return { label: 'See error', to: `${to.value}#connection` }
  if (status.value === 'not_checked') return { label: 'Check it', to: to.value }
  if (!props.server.tool_count && props.server.tools_new) return { label: 'Choose tools', to: `${to.value}#tools` }
  return null
})
</script>

<template>
  <article
    class="relative flex flex-col rounded-2xl border bg-default transition-colors hover:border-accented focus-within:ring-2 focus-within:ring-primary"
    :class="status === 'error' ? 'border-error/40' : status === 'tools_changed' || status === 'needs_sign_in' ? 'border-warning/50' : 'border-default'"
    data-testid="mcp-card"
  >
    <div class="p-4 space-y-2 flex-1">
      <div class="flex items-start justify-between gap-3">
        <h3 class="text-sm font-semibold min-w-0">
          <!-- The whole card opens the server (the link's area is stretched). -->
          <NuxtLink
            :to="to"
            class="truncate block after:absolute after:inset-0 after:rounded-2xl focus:outline-none"
          >
            {{ server.name }}
          </NuxtLink>
        </h3>
        <McpServerStatusPill
          :status="status"
          class="shrink-0"
        />
      </div>
      <p class="text-xs text-toned">
        {{ server.org_id ? (orgName ?? 'Organization') : 'Yours' }}<template v-if="!server.can_manage">
          · view only
        </template>
      </p>
      <p
        class="text-sm wrap-break-word line-clamp-2"
        :class="status === 'error' ? 'text-error-700 dark:text-error-300' : status === 'tools_changed' || status === 'needs_sign_in' ? 'text-warning-700 dark:text-warning-300' : 'text-default'"
      >
        {{ line }}
      </p>
      <p
        v-if="server.tools_total"
        class="text-xs text-toned tabular-nums"
      >
        {{ server.tool_count }} of {{ server.tools_total }} tools on<template v-if="server.tools_asking">
          · {{ server.tools_asking }} ask{{ server.tools_asking === 1 ? 's' : '' }} first
        </template>
      </p>
    </div>
    <div class="flex items-center gap-3 px-4 py-2.5 border-t border-default text-xs text-toned">
      <span class="truncate min-w-0">
        <template v-if="server.used_by">Used by {{ server.used_by }} agent{{ server.used_by === 1 ? '' : 's' }} · </template>{{ server.last_discovered_at ? `checked ${formatTimeAgo(server.last_discovered_at)}` : `added ${formatTimeAgo(server.created_at)}` }}
      </span>
      <UButton
        v-if="action"
        :to="action.to"
        :label="action.label"
        size="xs"
        color="neutral"
        variant="outline"
        trailing-icon="i-lucide-arrow-right"
        class="ml-auto relative z-10"
      />
    </div>
  </article>
</template>
