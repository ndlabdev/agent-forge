<script setup lang="ts">
import type { RunOut } from '~/types/run'

defineProps<{
  runs: RunOut[]
  isLoading: boolean
}>()
</script>

<template>
  <div>
    <div class="flex items-center justify-between mb-4">
      <h2 class="text-base font-semibold">
        Recent Runs
      </h2>
      <UButton
        v-if="runs.length > 0"
        to="/runs"
        variant="link"
        size="sm"
        trailing-icon="i-lucide-arrow-right"
      >
        View all
      </UButton>
    </div>

    <div
      v-if="isLoading"
      class="space-y-3"
    >
      <USkeleton
        v-for="i in 3"
        :key="i"
        class="h-16 rounded-xl"
      />
    </div>

    <div
      v-else-if="runs.length === 0"
      class="rounded-xl border border-dashed border-gray-300 dark:border-gray-700 p-8 text-center"
    >
      <UIcon
        name="i-lucide-play-circle"
        class="w-10 h-10 text-muted mx-auto mb-2"
      />
      <p class="text-sm font-medium">
        No runs yet
      </p>
      <p class="text-xs text-muted mt-1">
        Run an agent to see activity here
      </p>
    </div>

    <div
      v-else
      class="space-y-2"
    >
      <NuxtLink
        v-for="run in runs"
        :key="run.id"
        :to="`/runs/${run.id}`"
        class="flex items-center justify-between gap-3 rounded-xl border border-gray-200 dark:border-gray-800 bg-white dark:bg-gray-900 p-4 transition-all hover:shadow-md hover:border-gray-300 dark:hover:border-gray-700"
      >
        <div class="flex-1 min-w-0">
          <p class="text-sm font-medium truncate">
            {{ run.task }}
          </p>
          <div class="flex items-center gap-2 mt-1 text-xs text-muted">
            <span v-if="run.agent_name">{{ run.agent_name }}</span>
            <span>&middot;</span>
            <span>{{ formatTimeAgo(run.created_at) }}</span>
            <span v-if="run.duration_ms">&middot; {{ formatDuration(run.duration_ms) }}</span>
          </div>
        </div>
        <RunStatusBadge :status="run.status" />
      </NuxtLink>
    </div>
  </div>
</template>
