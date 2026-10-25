<script setup lang="ts">
import type { RunOut } from '~/types/run'
import { RUN_SOURCE } from '~/utils/runs'

defineProps<{
  runs: RunOut[]
  isLoading: boolean
  error: boolean
}>()
</script>

<template>
  <div class="h-full flex flex-col rounded-xl border border-default bg-default">
    <div class="flex items-center justify-between px-5 py-4 border-b border-default">
      <h2 class="text-sm font-semibold">
        Recent Runs
      </h2>
      <UButton
        v-if="runs.length > 0"
        to="/runs"
        variant="link"
        size="xs"
        trailing-icon="i-lucide-arrow-right"
      >
        View all
      </UButton>
    </div>

    <div
      v-if="isLoading"
      class="p-5 space-y-3"
    >
      <USkeleton
        v-for="i in 3"
        :key="i"
        class="h-14 rounded-lg"
      />
    </div>

    <div
      v-else-if="error"
      class="p-10 text-center"
    >
      <UIcon
        name="i-lucide-alert-triangle"
        class="size-8 text-red-400 mx-auto mb-3"
      />
      <p class="text-sm text-muted">
        Failed to load recent runs
      </p>
    </div>

    <div
      v-else-if="runs.length === 0"
      class="p-10 text-center"
    >
      <UIcon
        name="i-lucide-play-circle"
        class="size-8 text-muted mx-auto mb-3"
      />
      <p class="text-sm font-medium">
        No runs yet
      </p>
      <p class="text-xs text-muted mt-1">
        Run an agent, chat with one or put one on a schedule — its runs show here.
      </p>
    </div>

    <div
      v-else
      class="divide-y divide-default"
    >
      <NuxtLink
        v-for="run in runs"
        :key="run.id"
        :to="`/runs/${run.id}`"
        class="flex items-center justify-between gap-3 px-5 py-3.5 transition-colors hover:bg-elevated/50"
      >
        <div class="flex-1 min-w-0">
          <p class="text-sm font-medium truncate">
            {{ run.task }}
          </p>
          <div class="flex flex-wrap items-center gap-x-1.5 mt-1 text-xs text-toned">
            <span v-if="run.agent_name">{{ run.agent_name }}</span>
            <span v-if="run.agent_name">&middot;</span>
            <template v-if="run.source && run.source !== 'manual'">
              <span>{{ RUN_SOURCE[run.source].label }}</span>
              <span>&middot;</span>
            </template>
            <span>{{ formatTimeAgo(run.created_at) }}</span>
            <span v-if="run.duration_ms">&middot; {{ formatDuration(run.duration_ms) }}</span>
          </div>
        </div>
        <RunStatusBadge :status="run.status" />
      </NuxtLink>
    </div>
  </div>
</template>
