<script setup lang="ts">
import type { CustomToolOut } from '~/types/custom-tool'
import { MCP_RISK } from '~/utils/mcp'

/** A custom tool in the list (docs/CUSTOM_TOOLS_PLAN.md CT2): what it calls,
 * what it does, whose it is and who uses it. */
const props = defineProps<{ tool: CustomToolOut, orgName?: string | null }>()

const host = computed(() => {
  try {
    const u = props.tool.url_template.replace(/\{\{\w+\}\}/g, 'x')
    return new URL(u).host
  } catch {
    return props.tool.url_template
  }
})
const risk = computed(() => MCP_RISK[props.tool.risk ?? 'read_only'])
</script>

<template>
  <article
    class="relative flex flex-col rounded-2xl border border-default bg-default transition-colors hover:border-accented focus-within:ring-2 focus-within:ring-primary"
    data-testid="tool-card"
  >
    <div class="p-4 space-y-2 flex-1">
      <div class="flex items-start justify-between gap-3">
        <h3 class="text-sm font-semibold min-w-0">
          <NuxtLink
            :to="`/custom-tools/${tool.id}`"
            class="truncate block after:absolute after:inset-0 after:rounded-2xl focus:outline-none"
          >
            {{ tool.display_name }}
          </NuxtLink>
        </h3>
        <UBadge
          :color="risk.color"
          variant="outline"
          size="md"
          class="shrink-0"
        >
          {{ risk.label }}
        </UBadge>
      </div>
      <p class="text-xs text-toned font-mono truncate">
        {{ tool.http_method }} {{ host }}
      </p>
      <p class="text-sm text-toned line-clamp-2 wrap-break-word">
        {{ tool.description }}
      </p>
      <p class="text-xs text-toned">
        {{ tool.org_id ? (orgName ?? 'Organization') : 'Yours' }}<template v-if="!tool.can_manage">
          · view only
        </template><template v-if="tool.ask_before">
          · asks before running
        </template>
      </p>
    </div>
    <div class="flex items-center gap-3 px-4 py-2.5 border-t border-default text-xs text-toned">
      <span class="truncate">
        {{ tool.used_by ? `Used by ${tool.used_by} agent${tool.used_by === 1 ? '' : 's'}` : 'No agent uses it yet' }}
      </span>
      <span class="ml-auto shrink-0">changed {{ formatTimeAgo(tool.updated_at) }}</span>
    </div>
  </article>
</template>
