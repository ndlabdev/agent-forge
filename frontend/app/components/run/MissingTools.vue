<script setup lang="ts">
import { mcpUnavailable } from '~/utils/mcp'

/** Tools the agent has that this run couldn't use (docs/MCP_SERVERS_PLAN.md
 * §7.6): it went on without them, each with why (its MCP server, a custom tool deleted…). */
const props = defineProps<{ names: string[], agentId: string }>()

const { data } = useToolStatusQuery(() => props.names)
const why = computed(() => new Map((data.value?.data ?? []).map(s => [s.name, s])))
const rows = computed(() => props.names.map((n) => {
  const s = why.value.get(n)
  return { name: s?.tool ? `${s.tool}${s.server_name ? ` · ${s.server_name}` : ''}` : n, why: mcpUnavailable(s) }
}))
</script>

<template>
  <UAlert
    color="warning"
    variant="subtle"
    icon="i-lucide-unplug"
    :title="`This run went without ${names.length} of its agent's tools`"
    data-testid="run-missing-tools"
  >
    <template #description>
      <ul class="mt-1 space-y-0.5 text-sm">
        <li
          v-for="r in rows"
          :key="r.name"
        >
          <span class="font-medium">{{ r.name }}</span> — {{ r.why }}
        </li>
      </ul>
      <NuxtLink
        :to="`/agents/${agentId}#config`"
        class="mt-2 inline-block text-sm underline"
      >
        Review the agent's tools
      </NuxtLink>
    </template>
  </UAlert>
</template>
