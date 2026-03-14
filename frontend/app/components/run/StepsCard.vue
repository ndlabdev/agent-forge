<script setup lang="ts">
import type { ExecutionStep } from '~/types/run'

defineProps<{
  steps: ExecutionStep[]
}>()
</script>

<template>
  <div class="rounded-xl border border-gray-200 dark:border-gray-800 bg-white dark:bg-gray-900 overflow-hidden">
    <div class="flex items-center gap-2 px-5 py-3 border-b border-gray-100 dark:border-gray-800 bg-gray-50 dark:bg-gray-800/50">
      <UIcon
        name="i-lucide-list"
        class="w-4 h-4 text-indigo-600 dark:text-indigo-400"
      />
      <h3 class="text-sm font-semibold">
        Execution Steps
      </h3>
      <span class="text-xs text-muted ml-auto">
        {{ steps.length }} {{ steps.length === 1 ? 'step' : 'steps' }}
      </span>
    </div>
    <div class="p-5">
      <RunStepsTimeline :steps="steps" />
    </div>
  </div>
</template>
