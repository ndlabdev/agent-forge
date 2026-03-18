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
      Steps Breakdown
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
        <div class="flex items-center gap-2 px-4 py-2.5 border-b border-default bg-muted/30">
          <span class="text-xs font-mono text-muted">{{ run.id.slice(0, 8) }}</span>
          <UBadge
            color="neutral"
            variant="subtle"
            size="xs"
          >
            {{ run.steps?.length ?? 0 }} steps
          </UBadge>
        </div>
        <div class="p-4 space-y-2 max-h-96 overflow-y-auto">
          <div
            v-for="step in (run.steps ?? [])"
            :key="step.step"
            class="flex items-start gap-3 text-xs"
          >
            <span class="shrink-0 w-5 h-5 rounded-full bg-muted/50 flex items-center justify-center text-[10px] font-bold text-muted">
              {{ step.step }}
            </span>
            <div class="flex-1 min-w-0">
              <div class="flex items-center gap-2 flex-wrap">
                <span class="font-medium">{{ step.tokens.toLocaleString() }} tokens</span>
                <span
                  v-if="step.latency_ms"
                  class="text-muted"
                >{{ formatDuration(step.latency_ms) }}</span>
              </div>
              <div
                v-if="step.tool_calls?.length"
                class="flex flex-wrap gap-1 mt-1"
              >
                <UBadge
                  v-for="tc in step.tool_calls"
                  :key="tc.id"
                  :color="tc.is_error ? 'error' : 'success'"
                  variant="subtle"
                  size="xs"
                >
                  {{ tc.name }}
                </UBadge>
              </div>
            </div>
          </div>
          <p
            v-if="!run.steps?.length"
            class="text-xs text-muted italic"
          >
            No steps recorded
          </p>
        </div>
      </div>
    </div>
  </div>
</template>
