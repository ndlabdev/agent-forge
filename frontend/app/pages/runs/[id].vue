<script setup lang="ts">
import { useRunQuery } from '~/queries/useRuns'

definePageMeta({ middleware: 'auth' })

const route = useRoute()
const runId = route.params.id as string
const isLive = ref(false)

const { data: runData, isLoading, refetch } = useRunQuery(runId)
const run = computed(() => runData.value?.data)
const isActiveRun = computed(() => run.value?.status === 'pending' || run.value?.status === 'running')

watchEffect(() => {
  isLive.value = !!isActiveRun.value
})

async function onStreamDone() {
  await refetch()
  isLive.value = false
}
</script>

<template>
  <UDashboardPanel id="run-detail">
    <template #header>
      <UDashboardNavbar title="Run Detail">
        <template #leading>
          <UDashboardSidebarCollapse />
        </template>
        <template #right>
          <UButton
            to="/runs"
            color="neutral"
            variant="ghost"
            icon="i-lucide-arrow-left"
          >
            Back to Runs
          </UButton>
        </template>
      </UDashboardNavbar>
    </template>

    <template #body>
      <div
        v-if="isLoading"
        class="max-w-2xl space-y-4"
      >
        <USkeleton class="h-10 w-full rounded-lg" />
        <USkeleton class="h-32 w-full rounded-lg" />
      </div>

      <div
        v-else-if="run"
        class="max-w-2xl space-y-6"
      >
        <!-- Header -->
        <div class="flex items-start justify-between gap-3">
          <div class="flex-1 min-w-0">
            <p class="text-base font-medium">
              {{ run.task }}
            </p>
            <p class="text-xs text-muted mt-1">
              {{ new Date(run.created_at).toLocaleString() }}
            </p>
          </div>
          <RunStatusBadge :status="run.status" />
        </div>

        <!-- Meta info -->
        <div class="flex flex-wrap gap-4 text-sm text-muted">
          <span
            v-if="run.model_used"
            class="flex items-center gap-1"
          >
            <UIcon name="i-lucide-cpu" class="w-4 h-4" />
            {{ run.model_used }}
          </span>
          <span class="flex items-center gap-1">
            <UIcon name="i-lucide-timer" class="w-4 h-4" />
            {{ formatDuration(run.duration_ms) }}
          </span>
          <span
            v-if="run.credits_used != null"
            class="flex items-center gap-1"
          >
            <UIcon name="i-lucide-coins" class="w-4 h-4" />
            {{ formatCredits(run.credits_used) }}
          </span>
          <span
            v-if="run.total_tokens"
            class="flex items-center gap-1"
          >
            <UIcon name="i-lucide-hash" class="w-4 h-4" />
            {{ run.total_tokens.toLocaleString() }} tokens
          </span>
        </div>

        <!-- Live stream (while running) -->
        <div v-if="isLive">
          <RunLiveStream
            :run-id="runId"
            @done="onStreamDone"
          />
        </div>

        <!-- Result (after completion) -->
        <UCard v-if="run.result">
          <template #header>
            <h3 class="text-sm font-semibold">
              Result
            </h3>
          </template>
          <p class="text-sm whitespace-pre-wrap">
            {{ run.result }}
          </p>
        </UCard>

        <!-- Error -->
        <UAlert
          v-if="run.error_message"
          color="error"
          icon="i-lucide-x-circle"
          title="Run failed"
          :description="run.error_message"
        />

        <div class="flex items-center gap-2">
          <UButton
            v-if="run.agent_name"
            :to="`/agents/${run.agent_id}`"
            color="neutral"
            variant="outline"
            icon="i-lucide-bot"
          >
            {{ run.agent_name }}
          </UButton>
          <UBadge
            v-else
            color="neutral"
            variant="subtle"
            icon="i-lucide-bot-off"
          >
            Deleted agent
          </UBadge>
        </div>
      </div>
    </template>
  </UDashboardPanel>
</template>
