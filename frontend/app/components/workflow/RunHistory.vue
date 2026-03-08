<script setup lang="ts">
import type { RunStatus } from '~/types/run'
import { useWorkflowRunsQuery } from '~/queries/useWorkflows'

const props = defineProps<{
  workflowId: string
}>()

const { data: runsData, hasNextPage, isFetchingNextPage, fetchNextPage } = useWorkflowRunsQuery(props.workflowId)
const runs = computed(() => runsData.value?.pages.flatMap(p => p.data) ?? [])

const statusIndicator: Record<string, { color: string, ring: string }> = {
  pending: { color: 'bg-gray-400', ring: 'ring-gray-400/20' },
  running: { color: 'bg-blue-500', ring: 'ring-blue-500/20' },
  success: { color: 'bg-green-500', ring: 'ring-green-500/20' },
  error: { color: 'bg-red-500', ring: 'ring-red-500/20' },
  timeout: { color: 'bg-amber-500', ring: 'ring-amber-500/20' }
}
</script>

<template>
  <!-- Empty -->
  <UEmpty
    v-if="runs.length === 0"
    icon="i-lucide-clock"
    title="No runs yet"
    description="Run this workflow to see execution history here."
  />

  <!-- Run list -->
  <template v-else>
    <div class="space-y-1">
      <NuxtLink
        v-for="run in runs"
        :key="run.id"
        :to="`/workflows/runs/${run.id}`"
        class="group flex items-center gap-3 rounded-lg px-3 py-3 hover:bg-elevated transition-colors"
      >
        <!-- Status dot -->
        <span
          class="w-2 h-2 rounded-full ring-3 shrink-0"
          :class="[
            statusIndicator[run.status]?.color ?? 'bg-gray-400',
            statusIndicator[run.status]?.ring ?? 'ring-gray-400/20',
            { 'animate-pulse': run.status === 'running' }
          ]"
        />

        <!-- Content -->
        <div class="flex-1 min-w-0">
          <p class="text-sm truncate group-hover:text-primary transition-colors">
            {{ run.input }}
          </p>
          <div class="flex items-center gap-1.5 mt-1 text-xs text-muted">
            <span>Step {{ run.current_step }}/{{ run.total_steps }}</span>
            <template v-if="run.duration_ms">
              <span class="text-gray-300 dark:text-gray-600">&middot;</span>
              <span>{{ formatDuration(run.duration_ms) }}</span>
            </template>
            <template v-if="run.total_cost">
              <span class="text-gray-300 dark:text-gray-600">&middot;</span>
              <span>{{ formatCost(run.total_cost) }}</span>
            </template>
          </div>
        </div>

        <!-- Status + time -->
        <div class="flex items-center gap-3 shrink-0">
          <RunStatusBadge :status="(run.status as RunStatus)" />
          <span class="text-xs text-muted hidden sm:inline">
            {{ formatTimeAgo(run.created_at) }}
          </span>
        </div>

        <!-- Arrow -->
        <UIcon
          name="i-lucide-chevron-right"
          class="w-4 h-4 text-muted shrink-0 opacity-0 -translate-x-1 group-hover:opacity-100 group-hover:translate-x-0 transition-all"
        />
      </NuxtLink>
    </div>

    <!-- Load more -->
    <div
      v-if="hasNextPage"
      class="flex justify-center pt-4"
    >
      <UButton
        color="neutral"
        variant="ghost"
        :loading="isFetchingNextPage"
        @click="fetchNextPage()"
      >
        Load more
      </UButton>
    </div>
  </template>
</template>
