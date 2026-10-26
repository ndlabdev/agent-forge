<script setup lang="ts">
import type { AgentOut } from '~/types/agent'

/** Recently used first, like /agents — each with how healthy it is: its
 * success rate as a bar, its failures this week, when it last ran. */
defineProps<{
  agents: AgentOut[]
  isLoading: boolean
}>()

function health(a: AgentOut) {
  const rate = Math.round(a.success_rate)
  if (!a.total_runs) return { rate: null, bar: '', text: 'text-toned' }
  if (rate >= 95 && !a.recent_failed) return { rate, bar: 'bg-success', text: 'text-success' }
  if (rate >= 80) return { rate, bar: 'bg-warning', text: 'text-warning' }
  return { rate, bar: 'bg-error', text: 'text-error' }
}
function line(a: AgentOut) {
  if (!a.total_runs) return a.last_run_at ? `No finished runs · last tried ${formatTimeAgo(a.last_run_at)}` : 'Not run yet'
  return [
    `${a.total_runs} run${a.total_runs === 1 ? '' : 's'}`,
    a.recent_failed ? `${a.recent_failed} failed this week` : '',
    a.last_run_at ? `last ${formatTimeAgo(a.last_run_at)}` : ''
  ].filter(Boolean).join(' · ')
}
</script>

<template>
  <section
    class="rounded-xl border border-default bg-default"
    aria-labelledby="dash-agents-title"
  >
    <div class="flex items-center justify-between px-4 sm:px-5 py-3">
      <h2
        id="dash-agents-title"
        class="text-sm font-semibold"
      >
        Your agents
      </h2>
      <NuxtLink
        to="/agents"
        class="text-xs font-medium text-primary underline-offset-2 hover:underline"
        aria-label="All agents"
      >All →</NuxtLink>
    </div>

    <div
      v-if="isLoading"
      class="px-4 sm:px-5 pb-4 space-y-3"
    >
      <USkeleton
        v-for="i in 3"
        :key="i"
        class="h-10 rounded-lg"
      />
    </div>

    <p
      v-else-if="agents.length === 0"
      class="px-4 sm:px-5 pb-4 text-sm text-toned"
    >
      No agents yet. <NuxtLink
        to="/agents/new"
        class="underline underline-offset-2"
      >Make one</NuxtLink>
    </p>

    <ul
      v-else
      class="px-4 sm:px-5 pb-4 space-y-3.5"
      data-testid="dashboard-agents"
    >
      <li
        v-for="agent in agents.slice(0, 5)"
        :key="agent.id"
      >
        <div class="flex items-baseline justify-between gap-3">
          <NuxtLink
            :to="`/agents/${agent.id}`"
            class="text-sm font-medium truncate hover:underline underline-offset-2"
          >{{ agent.name }}</NuxtLink>
          <span
            class="text-sm font-semibold tabular-nums shrink-0"
            :class="health(agent).text"
          >{{ health(agent).rate === null ? '—' : `${health(agent).rate}%` }}</span>
        </div>
        <div
          v-if="health(agent).rate !== null"
          class="mt-1 h-1 rounded-full bg-elevated"
          role="img"
          :aria-label="`${health(agent).rate}% of its runs succeeded`"
        >
          <div
            class="h-1 rounded-full"
            :class="health(agent).bar"
            :style="{ width: `${health(agent).rate}%` }"
          />
        </div>
        <p class="mt-1 text-xs text-toned truncate">
          {{ line(agent) }}
        </p>
      </li>
    </ul>
  </section>
</template>
