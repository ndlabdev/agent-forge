<script setup lang="ts">
import type { RunOut } from '~/types/run'

defineProps<{
  runs: RunOut[]
  gridClass: string
}>()
</script>

<template>
  <div>
    <h3 class="text-sm font-semibold mb-3">
      Output Comparison
    </h3>
    <div
      class="grid gap-4"
      :class="gridClass"
    >
      <div
        v-for="run in runs"
        :key="run.id"
        class="rounded-xl border border-default bg-default overflow-hidden"
      >
        <div class="flex items-center justify-between px-4 py-2.5 border-b border-default bg-muted/30">
          <div class="flex items-center gap-2">
            <RunStatusBadge
              :status="run.status"
              size="sm"
            />
            <span
              class="text-xs text-toned line-clamp-1"
              :title="run.task"
            >{{ run.task }}</span>
          </div>
          <NuxtLink
            :to="`/runs/${run.id}`"
            class="text-xs text-primary hover:underline"
          >
            View details
          </NuxtLink>
        </div>
        <div class="p-4 max-h-96 overflow-y-auto">
          <MDC
            v-if="run.result"
            :value="citationsToMdc(run.result)"
            class="prose prose-sm dark:prose-invert max-w-none text-xs leading-relaxed"
          />
          <div
            v-else-if="run.error_message"
            class="text-xs text-red-600 dark:text-red-400"
          >
            {{ run.error_message }}
          </div>
          <p
            v-else
            class="text-xs text-muted italic"
          >
            No output available
          </p>
        </div>
      </div>
    </div>
  </div>
</template>
