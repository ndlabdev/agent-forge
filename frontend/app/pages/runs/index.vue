<script setup lang="ts">
import { useRunsQuery } from '~/queries/useRuns'

definePageMeta({ middleware: 'auth' })

const route = useRoute()
const agentFilter = computed(() => (route.query.agent_id as string) || undefined)

const { data: runsData, isLoading } = useRunsQuery(agentFilter)
const runs = computed(() => runsData.value?.data ?? [])
</script>

<template>
  <UDashboardPanel id="runs">
    <template #header>
      <UDashboardNavbar title="Run History">
        <template #leading>
          <UDashboardSidebarCollapse />
        </template>
      </UDashboardNavbar>
    </template>

    <template #body>
      <div class="space-y-4">
        <p class="text-sm text-muted">
          {{ runs.length }} run{{ runs.length !== 1 ? 's' : '' }}
        </p>

        <div
          v-if="isLoading"
          class="space-y-3"
        >
          <USkeleton
            v-for="i in 5"
            :key="i"
            class="h-20 rounded-lg"
          />
        </div>

        <CommonEmptyState
          v-else-if="runs.length === 0"
          icon="i-lucide-play-circle"
          title="No runs yet"
          description="Run an agent to see results here."
        >
          <UButton
            to="/agents"
            icon="i-lucide-bot"
            color="neutral"
            variant="outline"
          >
            Go to Agents
          </UButton>
        </CommonEmptyState>

        <div
          v-else
          class="space-y-3"
        >
          <RunCard
            v-for="run in runs"
            :key="run.id"
            :run="run"
          />
        </div>
      </div>
    </template>
  </UDashboardPanel>
</template>
