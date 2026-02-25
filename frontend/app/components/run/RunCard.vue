<script setup lang="ts">
import type { RunOut } from '~/types/api'

defineProps<{ run: RunOut }>()

function formatDuration(ms: number | null): string {
  if (!ms) return '—'
  if (ms < 1000) return `${ms}ms`
  return `${(ms / 1000).toFixed(1)}s`
}
</script>

<template>
  <UCard>
    <NuxtLink :to="`/dashboard/runs/${run.id}`" class="block">
      <div class="flex items-start justify-between gap-3">
        <div class="flex-1 min-w-0">
          <p class="text-sm font-medium line-clamp-2">{{ run.task }}</p>
          <div class="flex items-center gap-3 mt-2 text-xs text-muted flex-wrap">
            <span>{{ new Date(run.created_at).toLocaleString() }}</span>
            <span v-if="run.duration_ms">{{ formatDuration(run.duration_ms) }}</span>
            <span v-if="run.credits_used">{{ run.credits_used }} credit{{ run.credits_used !== 1 ? 's' : '' }}</span>
          </div>
        </div>
        <RunRunStatus :status="run.status" />
      </div>
    </NuxtLink>
  </UCard>
</template>
