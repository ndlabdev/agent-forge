<script setup lang="ts">
definePageMeta({ middleware: 'auth', layout: 'dashboard' })

const auth = useAuthStore()
const { $api } = useApi()

const { data: agentsData } = await useAsyncData('dashboard-agents', () =>
  $api<{ data: unknown[]; meta: { next_cursor: string | null } }>('/api/v1/agents?limit=1')
)

const { data: runsData } = await useAsyncData('dashboard-runs', () =>
  $api<{ data: unknown[]; meta: { next_cursor: string | null } }>('/api/v1/runs?limit=1')
)

const stats = computed(() => [
  {
    label: 'Credits remaining',
    value: auth.user?.credits ?? 0,
    icon: 'i-lucide-coins',
    color: 'text-primary'
  },
  {
    label: 'Total agents',
    value: agentsData.value ? (agentsData.value.data.length > 0 ? '1+' : '0') : '—',
    icon: 'i-lucide-bot',
    color: 'text-blue-500'
  },
  {
    label: 'Total runs',
    value: runsData.value ? (runsData.value.data.length > 0 ? '1+' : '0') : '—',
    icon: 'i-lucide-play-circle',
    color: 'text-green-500'
  },
  {
    label: 'Account tier',
    value: auth.user?.tier ?? '—',
    icon: 'i-lucide-award',
    color: 'text-amber-500'
  }
])
</script>

<template>
  <div class="space-y-6">
    <div>
      <h2 class="text-xl font-semibold">Welcome back{{ auth.user?.name ? `, ${auth.user.name}` : '' }}!</h2>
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
      <UButton to="/dashboard/agents" icon="i-lucide-bot">
        Manage Agents
      </UButton>
      <UButton to="/dashboard/runs" color="neutral" variant="outline" icon="i-lucide-play-circle">
        View Run History
      </UButton>
    </div>
  </div>
</template>
