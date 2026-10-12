<script setup lang="ts">
import type { StepRun } from '~/types/run'

// The agent runs made by a step of a multi-step agent's run.
defineProps<{ runs: StepRun[] }>()
</script>

<template>
  <div class="rounded-lg border border-gray-100 dark:border-gray-800 divide-y divide-gray-100 dark:divide-gray-800">
    <NuxtLink
      v-for="child in runs"
      :key="child.id"
      :to="`/runs/${child.id}`"
      class="flex items-start gap-3 px-3 py-2 hover:bg-gray-50 dark:hover:bg-gray-800/50 transition-colors"
    >
      <RunStatusBadge
        :status="child.status"
        class="shrink-0 mt-0.5"
      />
      <div class="flex-1 min-w-0">
        <p class="text-xs text-muted">
          <span class="font-medium text-default">{{ child.agent_name || 'Agent' }}</span>
          <span v-if="child.duration_ms"> · {{ formatDuration(child.duration_ms) }}</span>
          <span v-if="child.credits_used"> · {{ formatCredits(child.credits_used) }}</span>
        </p>
        <p
          v-if="child.result || child.error_message"
          class="text-sm mt-0.5 line-clamp-3 break-words"
          :class="child.error_message && !child.result ? 'text-red-600 dark:text-red-400' : ''"
        >
          {{ child.result || child.error_message }}
        </p>
      </div>
      <UIcon
        name="i-lucide-chevron-right"
        class="size-4 text-muted shrink-0 mt-0.5"
      />
    </NuxtLink>
  </div>
</template>
