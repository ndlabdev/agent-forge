<script setup lang="ts">
import type { AgentOut } from '~/types/agent'

// Recently used first, like /agents (docs/AGENTS_UI_PLAN.md §4).
defineProps<{
  agents: AgentOut[]
  isLoading: boolean
}>()

function stats(a: AgentOut) {
  if (!a.total_runs) return 'Not run yet'
  const parts = a.last_run_at ? [`Last run ${formatTimeAgo(a.last_run_at)}`] : []
  parts.push(`${Math.round(a.success_rate)}% of ${a.total_runs} run${a.total_runs === 1 ? '' : 's'}`)
  return parts.join(' · ')
}
</script>

<template>
  <div class="h-full flex flex-col rounded-xl border border-default bg-default">
    <div class="flex items-center justify-between px-5 py-4 border-b border-default">
      <h2 class="text-sm font-semibold">
        Your agents
      </h2>
      <UButton
        v-if="agents.length > 0"
        to="/agents"
        variant="link"
        size="xs"
        trailing-icon="i-lucide-arrow-right"
        class="primary-aa"
        aria-label="All agents"
      >
        All
      </UButton>
    </div>

    <div
      v-if="isLoading"
      class="p-5 space-y-3"
    >
      <USkeleton
        v-for="i in 3"
        :key="i"
        class="h-12 rounded-lg"
      />
    </div>

    <div
      v-else-if="agents.length === 0"
      class="p-10 text-center"
    >
      <UIcon
        name="i-lucide-bot"
        class="size-8 text-toned mx-auto mb-3"
      />
      <p class="text-sm font-medium">
        No agents yet
      </p>
      <p class="text-xs text-toned mt-1">
        Start from one in the Gallery, or make your own.
      </p>
      <UButton
        to="/agents/new"
        size="sm"
        variant="soft"
        class="mt-4 primary-aa"
        icon="i-lucide-plus"
      >
        New agent
      </UButton>
    </div>

    <ul
      v-else
      class="divide-y divide-default"
      data-testid="dashboard-agents"
    >
      <li
        v-for="agent in agents.slice(0, 5)"
        :key="agent.id"
      >
        <NuxtLink
          :to="`/agents/${agent.id}`"
          class="flex items-center gap-3 px-5 py-3 transition-colors hover:bg-elevated/50"
        >
          <div class="flex items-center justify-center size-8 rounded-lg bg-primary-100 dark:bg-primary-900/30 shrink-0">
            <UIcon
              name="i-lucide-bot"
              class="size-4 text-primary"
            />
          </div>
          <div class="flex-1 min-w-0">
            <p class="text-sm font-medium truncate">
              {{ agent.name }}
            </p>
            <p class="text-xs text-toned truncate">
              {{ stats(agent) }}
            </p>
          </div>
          <UBadge
            v-if="agent.recent_failed"
            color="error"
            variant="outline"
            size="sm"
            class="shrink-0"
            :label="`${agent.recent_failed} failed`"
            :title="`${agent.recent_failed} failed run${agent.recent_failed === 1 ? '' : 's'} in the last 7 days`"
          />
          <UIcon
            name="i-lucide-chevron-right"
            class="size-4 text-toned shrink-0"
          />
        </NuxtLink>
      </li>
    </ul>
  </div>
</template>
