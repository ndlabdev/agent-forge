<script setup lang="ts">
import { useAgentsQuery } from '~/queries/useAgents'
import { useCreditsQuery } from '~/queries/useCredits'
import { useRunsQuery } from '~/queries/useRuns'
import { useUserQuery } from '~/queries/useUser'

definePageMeta({ middleware: 'auth' })

const { data: userData } = useUserQuery()
const user = computed(() => userData.value?.data)
const { data: agentsData, isLoading: agentsLoading } = useAgentsQuery()
const { data: runsData, isLoading: runsLoading } = useRunsQuery()
const { data: credits } = useCreditsQuery()

const agents = computed(() => agentsData.value?.pages.flatMap(p => p.data) ?? [])
const runs = computed(() => runsData.value?.pages.flatMap(p => p.data) ?? [])
const recentRuns = computed(() => runs.value.slice(0, 5))

const greeting = computed(() => {
  const hour = new Date().getHours()
  if (hour < 12) return 'Good morning'
  if (hour < 18) return 'Good afternoon'
  return 'Good evening'
})

const stats = computed(() => [
  {
    label: 'Credits',
    value: credits.value ?? 0,
    icon: 'i-lucide-coins',
    iconBg: 'bg-amber-100 dark:bg-amber-900/30',
    iconColor: 'text-amber-600 dark:text-amber-400'
  },
  {
    label: 'Agents',
    value: agents.value.length,
    icon: 'i-lucide-bot',
    iconBg: 'bg-blue-100 dark:bg-blue-900/30',
    iconColor: 'text-blue-600 dark:text-blue-400'
  },
  {
    label: 'Total Runs',
    value: runs.value.length,
    icon: 'i-lucide-play-circle',
    iconBg: 'bg-green-100 dark:bg-green-900/30',
    iconColor: 'text-green-600 dark:text-green-400'
  },
  {
    label: 'Tier',
    value: user.value?.tier ?? '\u2014',
    icon: 'i-lucide-award',
    iconBg: 'bg-violet-100 dark:bg-violet-900/30',
    iconColor: 'text-violet-600 dark:text-violet-400'
  }
])

const quickActions = [
  {
    label: 'New Agent',
    description: 'Create and configure a new AI agent',
    icon: 'i-lucide-plus-circle',
    to: '/agents/new',
    color: 'bg-primary-50 dark:bg-primary-950/50 border-primary-200 dark:border-primary-800'
  },
  {
    label: 'View Agents',
    description: 'Manage your existing agents',
    icon: 'i-lucide-bot',
    to: '/agents',
    color: 'bg-blue-50 dark:bg-blue-950/50 border-blue-200 dark:border-blue-800'
  },
  {
    label: 'Run History',
    description: 'View past agent executions',
    icon: 'i-lucide-history',
    to: '/runs',
    color: 'bg-green-50 dark:bg-green-950/50 border-green-200 dark:border-green-800'
  }
]
</script>

<template>
  <UDashboardPanel id="home">
    <template #header>
      <UDashboardNavbar title="Dashboard">
        <template #leading>
          <UDashboardSidebarCollapse />
        </template>
        <template #right>
          <BillingCreditBalance />
          <UColorModeButton
            size="sm"
            variant="ghost"
            color="neutral"
          />
        </template>
      </UDashboardNavbar>
    </template>

    <template #body>
      <div class="space-y-8">
        <!-- Hero greeting -->
        <div
          class="relative overflow-hidden rounded-2xl bg-gradient-to-br from-primary-500 to-primary-700 dark:from-primary-800 dark:to-primary-950 p-8 text-white"
        >
          <div class="absolute -top-10 -right-10 w-40 h-40 bg-white/10 rounded-full blur-2xl" />
          <div class="absolute bottom-0 left-1/3 w-32 h-32 bg-white/5 rounded-full blur-xl" />

          <div class="relative z-10">
            <p class="text-sm font-medium text-white/70">
              {{ greeting }}
            </p>
            <h1 class="text-2xl font-bold mt-1">
              {{ user?.name || 'Welcome back' }}
            </h1>
            <p class="text-sm text-white/60 mt-2 max-w-lg">
              Here's what's happening with your AI agents today.
            </p>
          </div>
        </div>

        <!-- Stats grid -->
        <div class="grid grid-cols-2 lg:grid-cols-4 gap-4">
          <div
            v-for="stat in stats"
            :key="stat.label"
            class="flex items-center gap-4 rounded-xl border border-gray-200 dark:border-gray-800 bg-white dark:bg-gray-900 p-4 transition-shadow hover:shadow-md"
          >
            <div
              class="flex items-center justify-center w-11 h-11 rounded-xl shrink-0"
              :class="stat.iconBg"
            >
              <UIcon
                :name="stat.icon"
                class="w-5 h-5"
                :class="stat.iconColor"
              />
            </div>
            <div>
              <p class="text-2xl font-bold leading-none">
                {{ stat.value }}
              </p>
              <p class="text-xs text-muted mt-1">
                {{ stat.label }}
              </p>
            </div>
          </div>
        </div>

        <!-- Two-column layout -->
        <div class="grid grid-cols-1 lg:grid-cols-3 gap-6">
          <!-- Recent runs -->
          <div class="lg:col-span-2">
            <div class="flex items-center justify-between mb-4">
              <h2 class="text-base font-semibold">
                Recent Runs
              </h2>
              <UButton
                v-if="runs.length > 0"
                to="/runs"
                variant="link"
                size="sm"
                trailing-icon="i-lucide-arrow-right"
              >
                View all
              </UButton>
            </div>

            <div
              v-if="runsLoading"
              class="space-y-3"
            >
              <USkeleton
                v-for="i in 3"
                :key="i"
                class="h-16 rounded-xl"
              />
            </div>

            <div
              v-else-if="recentRuns.length === 0"
              class="rounded-xl border border-dashed border-gray-300 dark:border-gray-700 p-8 text-center"
            >
              <UIcon
                name="i-lucide-play-circle"
                class="w-10 h-10 text-muted mx-auto mb-2"
              />
              <p class="text-sm font-medium">
                No runs yet
              </p>
              <p class="text-xs text-muted mt-1">
                Run an agent to see activity here
              </p>
            </div>

            <div
              v-else
              class="space-y-2"
            >
              <NuxtLink
                v-for="run in recentRuns"
                :key="run.id"
                :to="`/runs/${run.id}`"
                class="flex items-center justify-between gap-3 rounded-xl border border-gray-200 dark:border-gray-800 bg-white dark:bg-gray-900 p-4 transition-all hover:shadow-md hover:border-gray-300 dark:hover:border-gray-700"
              >
                <div class="flex-1 min-w-0">
                  <p class="text-sm font-medium truncate">
                    {{ run.task }}
                  </p>
                  <div class="flex items-center gap-2 mt-1 text-xs text-muted">
                    <span v-if="run.agent_name">{{ run.agent_name }}</span>
                    <span>&middot;</span>
                    <span>{{ new Date(run.created_at).toLocaleDateString() }}</span>
                    <span v-if="run.duration_ms">&middot; {{ formatDuration(run.duration_ms) }}</span>
                  </div>
                </div>
                <RunStatusBadge :status="run.status" />
              </NuxtLink>
            </div>
          </div>

          <!-- Right sidebar -->
          <div>
            <!-- Quick actions -->
            <h2 class="text-base font-semibold mb-4">
              Quick Actions
            </h2>

            <div class="space-y-3">
              <NuxtLink
                v-for="action in quickActions"
                :key="action.to"
                :to="action.to"
                class="flex items-center gap-3.5 rounded-xl border p-4 transition-all hover:shadow-md"
                :class="action.color"
              >
                <div
                  class="flex items-center justify-center w-10 h-10 rounded-lg bg-white dark:bg-gray-900 shadow-sm shrink-0"
                >
                  <UIcon
                    :name="action.icon"
                    class="w-5 h-5 text-gray-700 dark:text-gray-300"
                  />
                </div>
                <div>
                  <p class="text-sm font-semibold">
                    {{ action.label }}
                  </p>
                  <p class="text-xs text-muted">
                    {{ action.description }}
                  </p>
                </div>
              </NuxtLink>
            </div>

            <!-- Top agents mini-list -->
            <div
              v-if="agents.length > 0"
              class="mt-6"
            >
              <div class="flex items-center justify-between mb-3">
                <h2 class="text-base font-semibold">
                  Your Agents
                </h2>
                <UButton
                  to="/agents"
                  variant="link"
                  size="sm"
                  trailing-icon="i-lucide-arrow-right"
                >
                  All
                </UButton>
              </div>

              <div class="space-y-2">
                <NuxtLink
                  v-for="agent in agents.slice(0, 3)"
                  :key="agent.id"
                  :to="`/agents/${agent.id}`"
                  class="flex items-center gap-3 rounded-xl border border-gray-200 dark:border-gray-800 bg-white dark:bg-gray-900 p-3 transition-all hover:shadow-md hover:border-gray-300 dark:hover:border-gray-700"
                >
                  <div
                    class="flex items-center justify-center w-8 h-8 rounded-lg bg-primary-100 dark:bg-primary-900/30 shrink-0"
                  >
                    <UIcon
                      name="i-lucide-bot"
                      class="w-4 h-4 text-primary"
                    />
                  </div>
                  <div class="flex-1 min-w-0">
                    <p class="text-sm font-medium truncate">
                      {{ agent.name }}
                    </p>
                    <p class="text-xs text-muted">
                      {{ agent.total_runs }} runs
                    </p>
                  </div>
                  <UIcon
                    name="i-lucide-chevron-right"
                    class="w-4 h-4 text-muted shrink-0"
                  />
                </NuxtLink>
              </div>
            </div>

            <div
              v-else-if="!agentsLoading"
              class="mt-6 rounded-xl border border-dashed border-gray-300 dark:border-gray-700 p-6 text-center"
            >
              <UIcon
                name="i-lucide-bot"
                class="w-8 h-8 text-muted mx-auto mb-2"
              />
              <p class="text-sm font-medium">
                No agents yet
              </p>
              <UButton
                to="/agents/new"
                size="sm"
                variant="soft"
                class="mt-3"
                icon="i-lucide-plus"
              >
                Create first agent
              </UButton>
            </div>
          </div>
        </div>
      </div>
    </template>
  </UDashboardPanel>
</template>
