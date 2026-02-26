<script setup lang="ts">
import { useAgentsQuery } from '~/queries/useAgents'
import { useCreditsQuery } from '~/queries/useCredits'
import { useRunsQuery } from '~/queries/useRuns'

definePageMeta({ middleware: 'auth' })

const { user } = useAuth()
const { data: agentsData } = useAgentsQuery()
const { data: runsData } = useRunsQuery()
const { data: credits } = useCreditsQuery()

const stats = computed(() => [
  {
    label: 'Credits remaining',
    value: credits.value ?? 0,
    icon: 'i-lucide-coins',
    color: 'text-primary'
  },
  {
    label: 'Total agents',
    value: agentsData.value ? agentsData.value.data.length : '\u2014',
    icon: 'i-lucide-bot',
    color: 'text-blue-500'
  },
  {
    label: 'Total runs',
    value: runsData.value ? runsData.value.data.length : '\u2014',
    icon: 'i-lucide-play-circle',
    color: 'text-green-500'
  },
  {
    label: 'Account tier',
    value: user.value?.tier ?? '\u2014',
    icon: 'i-lucide-award',
    color: 'text-amber-500'
  }
])
</script>

<template>
  <div class="space-y-6">
    <div>
      <h2 class="text-xl font-semibold">Welcome back{{ user?.name ? `, ${user.name}` : '' }}!</h2>
      <p class="text-sm text-muted mt-1">Here's a quick overview of your account.</p>
    </div>

    <div class="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
      <UCard v-for="stat in stats" :key="stat.label">
        <div class="flex items-center gap-3">
          <UIcon :name="stat.icon" class="w-8 h-8 shrink-0" :class="stat.color" />
          <div>
            <p class="text-2xl font-bold">{{ stat.value }}</p>
            <p class="text-sm text-muted">{{ stat.label }}</p>
          </div>
        </div>
      </UCard>
    </div>

    <div class="flex gap-3">
      <UButton to="/agents" icon="i-lucide-bot">
        Manage Agents
      </UButton>
      <UButton to="/runs" color="neutral" variant="outline" icon="i-lucide-play-circle">
        View Run History
      </UButton>
    </div>
  </div>
</template>
