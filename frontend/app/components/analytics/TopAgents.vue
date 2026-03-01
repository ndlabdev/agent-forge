<script setup lang="ts">
import type { TopAgentItem } from '~/types/analytics'

defineProps<{
  agents: TopAgentItem[]
  loading: boolean
}>()

const RANK_CLASSES: Record<number, string> = {
  0: 'bg-amber-100 dark:bg-amber-900/30 text-amber-700 dark:text-amber-400',
  1: 'bg-gray-200 dark:bg-gray-700 text-gray-600 dark:text-gray-300',
  2: 'bg-orange-100 dark:bg-orange-900/30 text-orange-700 dark:text-orange-400'
}
</script>

<template>
  <div class="rounded-xl border border-gray-200 dark:border-gray-800 bg-white dark:bg-gray-900">
    <div class="flex items-center justify-between px-5 pt-5">
      <div>
        <h3 class="text-sm font-semibold">
          Top Agents
        </h3>
        <p class="text-xs text-muted mt-0.5">
          Most active agents by run count
        </p>
      </div>
      <UButton
        to="/agents"
        size="xs"
        variant="ghost"
        color="neutral"
        trailing-icon="i-lucide-arrow-right"
      >
        View all
      </UButton>
    </div>

    <div class="px-5 pb-5 pt-2">
      <div v-if="loading">
        <USkeleton
          v-for="i in 5"
          :key="i"
          class="h-16 rounded-lg mb-2"
        />
      </div>

      <div
        v-else-if="agents.length === 0"
        class="py-8 flex flex-col items-center justify-center gap-3"
      >
        <div class="flex items-center justify-center w-12 h-12 rounded-xl bg-gray-100 dark:bg-gray-800">
          <UIcon
            name="i-lucide-bot"
            class="w-6 h-6 text-muted"
          />
        </div>
        <p class="text-sm text-muted">
          No agents used in this period
        </p>
      </div>

      <div
        v-else
        class="space-y-1"
      >
        <NuxtLink
          v-for="(agent, idx) in agents"
          :key="agent.agent_id"
          :to="`/agents/${agent.agent_id}`"
          class="flex items-center gap-3 sm:gap-4 py-3 px-3 rounded-lg hover:bg-gray-50 dark:hover:bg-gray-800/60 transition-colors group"
        >
          <!-- Rank -->
          <div
            class="flex items-center justify-center w-7 h-7 rounded-md text-xs font-bold shrink-0"
            :class="RANK_CLASSES[idx] ?? 'bg-gray-100 dark:bg-gray-800 text-muted'"
          >
            {{ idx + 1 }}
          </div>

          <!-- Agent icon -->
          <div class="flex items-center justify-center w-9 h-9 rounded-lg bg-primary-50 dark:bg-primary-950/50 shrink-0 group-hover:bg-primary-100 dark:group-hover:bg-primary-900/50 transition-colors">
            <UIcon
              name="i-lucide-bot"
              class="w-4.5 h-4.5 text-primary"
            />
          </div>

          <!-- Info -->
          <div class="flex-1 min-w-0">
            <p class="text-sm font-medium truncate group-hover:text-primary transition-colors">
              {{ agent.agent_name }}
            </p>
            <p class="text-xs text-muted mt-0.5">
              {{ agent.run_count }} runs
            </p>
          </div>

          <!-- Success rate bar (desktop) -->
          <div class="hidden sm:flex items-center gap-3 shrink-0">
            <div class="w-20 h-1.5 rounded-full bg-gray-100 dark:bg-gray-800 overflow-hidden">
              <div
                class="h-full rounded-full transition-all duration-500"
                :class="getSuccessRateBg(Math.round(agent.success_rate * 100))"
                :style="{ width: `${Math.round(agent.success_rate * 100)}%` }"
              />
            </div>
            <p
              class="text-sm font-semibold tabular-nums w-12 text-right"
              :class="getSuccessRateColor(Math.round(agent.success_rate * 100))"
            >
              {{ Math.round(agent.success_rate * 100) }}%
            </p>
          </div>

          <!-- Success rate (mobile) -->
          <p
            class="sm:hidden text-sm font-semibold tabular-nums"
            :class="getSuccessRateColor(Math.round(agent.success_rate * 100))"
          >
            {{ Math.round(agent.success_rate * 100) }}%
          </p>
        </NuxtLink>
      </div>
    </div>
  </div>
</template>
