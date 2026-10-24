<script setup lang="ts">
import type { McpUsage } from '~/types/mcp-server'

/** Which agents use a server's tools, and how each tool did over the last
 * days (docs/MCP_SERVERS_PLAN.md §8.4 Usage). Agents you can't use are a count. */
const props = defineProps<{ usage: McpUsage | null, loading?: boolean }>()

const used = computed(() => (props.usage?.tools ?? []).filter(t => t.used_by || t.calls))
const ms = (v: number | null) => v == null ? '—' : v < 1000 ? `${v} ms` : `${(v / 1000).toFixed(1)} s`
</script>

<template>
  <div
    class="space-y-5"
    data-testid="mcp-usage"
  >
    <div
      v-if="loading && !usage"
      class="space-y-2"
      aria-busy="true"
    >
      <USkeleton class="h-20 rounded-2xl" />
      <USkeleton class="h-40 rounded-2xl" />
    </div>
    <template v-else-if="usage">
      <section class="space-y-2">
        <h2 class="text-sm font-semibold">
          Agents that use it
        </h2>
        <p
          v-if="!usage.agents.length && !usage.others"
          class="text-sm text-toned"
        >
          No agent uses its tools yet. Add them from an agent's Configuration → Tools.
        </p>
        <ul
          v-else
          class="divide-y divide-default rounded-xl border border-default"
        >
          <li
            v-for="a in usage.agents"
            :key="a.id"
            class="p-3 flex flex-wrap items-center gap-x-3 gap-y-1"
          >
            <NuxtLink
              :to="`/agents/${a.id}`"
              class="text-sm font-medium underline-offset-2 hover:underline"
            >
              {{ a.name }}
            </NuxtLink>
            <span class="text-xs text-toned">
              {{ a.tools.join(', ') }}<template v-if="a.asks_before.length">
                · asks before {{ a.asks_before.join(', ') }}
              </template>
            </span>
          </li>
          <li
            v-if="usage.others"
            class="p-3 text-sm text-toned"
          >
            and {{ usage.others }} other agent{{ usage.others === 1 ? '' : 's' }} you don't have access to
          </li>
        </ul>
      </section>

      <section class="space-y-2">
        <h2 class="text-sm font-semibold">
          Its tools, last {{ usage.days }} days
        </h2>
        <p
          v-if="!used.length"
          class="text-sm text-toned"
        >
          No calls yet.
        </p>
        <div
          v-else
          class="overflow-x-auto rounded-xl border border-default"
        >
          <table class="w-full text-sm">
            <thead class="text-left text-toned text-xs">
              <tr>
                <th
                  scope="col"
                  class="px-3 py-2 font-medium"
                >
                  Tool
                </th>
                <th
                  scope="col"
                  class="px-3 py-2 font-medium text-right"
                >
                  Agents
                </th>
                <th
                  scope="col"
                  class="px-3 py-2 font-medium text-right"
                >
                  Calls
                </th>
                <th
                  scope="col"
                  class="px-3 py-2 font-medium text-right"
                >
                  Errors
                </th>
                <th
                  scope="col"
                  class="px-3 py-2 font-medium text-right"
                >
                  Typical time
                </th>
              </tr>
            </thead>
            <tbody>
              <tr
                v-for="t in used"
                :key="t.id"
                class="border-t border-default"
              >
                <th
                  scope="row"
                  class="px-3 py-2 font-mono font-normal text-left"
                >
                  {{ t.name }}
                </th>
                <td class="px-3 py-2 text-right tabular-nums">
                  {{ t.used_by }}
                </td>
                <td class="px-3 py-2 text-right tabular-nums">
                  {{ t.calls }}
                </td>
                <td
                  class="px-3 py-2 text-right tabular-nums"
                  :class="t.errors ? 'text-error-700 dark:text-error-300' : ''"
                >
                  {{ t.errors }}
                </td>
                <td class="px-3 py-2 text-right tabular-nums">
                  {{ ms(t.median_ms) }}
                </td>
              </tr>
            </tbody>
          </table>
        </div>
      </section>
    </template>
  </div>
</template>
