<script setup lang="ts">
const actions = [
  {
    label: 'New Agent',
    description: 'Start from a template or create from scratch',
    icon: 'i-lucide-layout-template',
    to: '/agents/new',
    color: 'bg-primary-50 dark:bg-primary-950/50 border-primary-200 dark:border-primary-800'
  },
  {
    label: 'View Agents',
    description: 'Manage your existing agents',
    icon: 'i-lucide-bot',
    to: '/agents',
    color: 'bg-blue-50 dark:bg-blue-950/50 border-blue-200 dark:border-blue-800'
  },
  {
    label: 'Run History',
    description: 'View past agent executions',
    icon: 'i-lucide-history',
    to: '/runs',
    color: 'bg-green-50 dark:bg-green-950/50 border-green-200 dark:border-green-800'
  }
]
</script>

<template>
  <div>
    <h2 class="text-base font-semibold mb-4">
      Quick Actions
    </h2>

    <div class="space-y-3">
      <NuxtLink
        v-for="action in actions"
        :key="action.to"
        :to="action.to"
        class="flex items-center gap-3.5 rounded-xl border p-4 transition-all hover:shadow-md"
        :class="action.color"
      >
        <div class="flex items-center justify-center w-10 h-10 rounded-lg bg-white dark:bg-gray-900 shadow-sm shrink-0">
          <UIcon
            :name="action.icon"
            class="w-5 h-5 text-gray-700 dark:text-gray-300"
          />
        </div>
        <div>
          <p class="text-sm font-semibold">
            {{ action.label }}
          </p>
          <p class="text-xs text-muted">
            {{ action.description }}
          </p>
        </div>
      </NuxtLink>
    </div>
  </div>
</template>
