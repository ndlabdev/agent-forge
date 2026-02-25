<script setup lang="ts">
import type { RunOut } from '~/types/api'

definePageMeta({ middleware: 'auth', layout: 'dashboard' })

const route = useRoute()
const { $api } = useApi()

const runId = route.params.id as string
const isLive = ref(false)

const { data: runRes, error, refresh } = await useAsyncData(`run-${runId}`, () =>
  $api<{ data: RunOut }>(`/api/v1/runs/${runId}`)
)

if (error.value) {
  await navigateTo('/dashboard/runs')
}

const run = computed(() => runRes.value?.data)
const isActiveRun = computed(() => run.value?.status === 'pending' || run.value?.status === 'running')

// Show live stream if run is still active
watchEffect(() => {
  isLive.value = !!isActiveRun.value
})

// Poll to refresh run data when live stream marks done
async function onStreamDone() {
  await refresh()
  isLive.value = false
}

function formatDuration(ms: number | null): string {
  if (!ms) return '—'
  return ms < 1000 ? `${ms}ms` : `${(ms / 1000).toFixed(1)}s`
}
</script>

<template>
  <div v-if="run" class="max-w-2xl space-y-6">
    <!-- Header -->
    <div class="flex items-start justify-between gap-3">
      <div class="flex-1 min-w-0">
        <p class="text-base font-medium">{{ run.task }}</p>
        <p class="text-xs text-muted mt-1">{{ new Date(run.created_at).toLocaleString() }}</p>
      </div>
      <RunRunStatus :status="run.status" />
    </div>

    <!-- Meta info -->
    <div class="flex flex-wrap gap-4 text-sm text-muted">
      <span v-if="run.model_used" class="flex items-center gap-1">
        <UIcon name="i-lucide-cpu" class="w-4 h-4" />
        {{ run.model_used }}
      </span>
      <span class="flex items-center gap-1">
        <UIcon name="i-lucide-timer" class="w-4 h-4" />
        {{ formatDuration(run.duration_ms) }}
      </span>
      <span v-if="run.credits_used != null" class="flex items-center gap-1">
        <UIcon name="i-lucide-coins" class="w-4 h-4" />
        {{ run.credits_used }} credit{{ run.credits_used !== 1 ? 's' : '' }}
      </span>
      <span v-if="run.total_tokens" class="flex items-center gap-1">
        <UIcon name="i-lucide-hash" class="w-4 h-4" />
        {{ run.total_tokens.toLocaleString() }} tokens
      </span>
    </div>

    <!-- Live stream (while running) -->
    <div v-if="isLive">
      <RunRunLiveStream :run-id="runId" @done="onStreamDone" />
    </div>

    <!-- Result (after completion) -->
    <UCard v-if="run.result">
      <template #header>
        <h3 class="text-sm font-semibold">Result</h3>
      </template>
      <p class="text-sm whitespace-pre-wrap">{{ run.result }}</p>
    </UCard>

    <!-- Error -->
    <UAlert
      v-if="run.error_message"
      color="error"
      icon="i-lucide-x-circle"
      title="Run failed"
      :description="run.error_message"
    />

    <div class="flex gap-3">
      <UButton to="/dashboard/runs" color="neutral" variant="outline" icon="i-lucide-arrow-left">
        Back to Runs
      </UButton>
      <UButton :to="`/dashboard/agents/${run.agent_id}`" color="neutral" variant="outline" icon="i-lucide-bot">
        View Agent
      </UButton>
    </div>
  </div>
</template>
