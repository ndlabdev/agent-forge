<script setup lang="ts">
import type { AgentOut } from '~/types/agent'

defineProps<{
  agents: AgentOut[]
  isLoading: boolean
}>()
</script>

<template>
  <div
    v-if="agents.length > 0"
    class="mt-6"
  >
    <div class="flex items-center justify-between mb-3">
      <h2 class="text-base font-semibold">
        Your Agents
      </h2>
      <UButton
        to="/agents"
        variant="link"
        size="sm"
        trailing-icon="i-lucide-arrow-right"
      >
        All
      </UButton>
    </div>

    <div class="space-y-2">
      <NuxtLink
        v-for="agent in agents.slice(0, 3)"
        :key="agent.id"
        :to="`/agents/${agent.id}`"
        class="flex items-center gap-3 rounded-xl border border-gray-200 dark:border-gray-800 bg-white dark:bg-gray-900 p-3 transition-all hover:shadow-md hover:border-gray-300 dark:hover:border-gray-700"
      >
        <div class="flex items-center justify-center w-8 h-8 rounded-lg bg-primary-100 dark:bg-primary-900/30 shrink-0">
          <UIcon
            name="i-lucide-bot"
            class="w-4 h-4 text-primary"
          />
        </div>
        <div class="flex-1 min-w-0">
          <p class="text-sm font-medium truncate">
            {{ agent.name }}
          </p>
          <p class="text-xs text-muted">
            {{ agent.total_runs }} runs
          </p>
        </div>
        <UIcon
          name="i-lucide-chevron-right"
          class="w-4 h-4 text-muted shrink-0"
        />
      </NuxtLink>
    </div>
  </div>

  <div
    v-else-if="!isLoading"
    class="mt-6 rounded-xl border border-dashed border-gray-300 dark:border-gray-700 p-6 text-center"
  >
    <UIcon
      name="i-lucide-bot"
      class="w-8 h-8 text-muted mx-auto mb-2"
    />
    <p class="text-sm font-medium">
      No agents yet
    </p>
    <p class="text-xs text-muted mt-1">
      Start from a template or create from scratch.
    </p>
    <UButton
      to="/agents/new"
      size="sm"
      variant="soft"
      class="mt-3"
      icon="i-lucide-layout-template"
    >
      Browse Templates
    </UButton>
  </div>
</template>
