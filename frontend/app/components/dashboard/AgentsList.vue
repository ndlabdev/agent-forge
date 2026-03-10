<script setup lang="ts">
import type { AgentOut } from '~/types/agent'

defineProps<{
  agents: AgentOut[]
  isLoading: boolean
}>()
</script>

<template>
  <div class="h-full flex flex-col rounded-xl border border-default bg-default">
    <div class="flex items-center justify-between px-5 py-4 border-b border-default">
      <h2 class="text-sm font-semibold">
        Your Agents
      </h2>
      <UButton
        v-if="agents.length > 0"
        to="/agents"
        variant="link"
        size="xs"
        trailing-icon="i-lucide-arrow-right"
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
        class="size-8 text-muted mx-auto mb-3"
      />
      <p class="text-sm font-medium">
        No agents yet
      </p>
      <p class="text-xs text-muted mt-1">
        Create your first agent to get started.
      </p>
      <UButton
        to="/agents/new"
        size="sm"
        variant="soft"
        class="mt-4"
        icon="i-lucide-plus"
      >
        New Agent
      </UButton>
    </div>

    <div
      v-else
      class="divide-y divide-default"
    >
      <NuxtLink
        v-for="agent in agents.slice(0, 5)"
        :key="agent.id"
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
          <p class="text-xs text-muted">
            {{ agent.total_runs }} runs
          </p>
        </div>
        <UIcon
          name="i-lucide-chevron-right"
          class="size-4 text-muted shrink-0"
        />
      </NuxtLink>
    </div>
  </div>
</template>
