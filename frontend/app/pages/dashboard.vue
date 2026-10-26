<script setup lang="ts">
import { useAgentsQuery } from '~/queries/useAgents'
import { useDashboardSummaryQuery } from '~/queries/useDashboard'
import { useUserQuery } from '~/queries/useUser'
import { getErrorMessage } from '~/utils/error'

definePageMeta({ middleware: 'auth' })

// docs/DASHBOARD_PLAN.md: what needs you → what runs now and next → how the
// period went → back to what you were doing. Numbers, runs, agents and credits
// are the selected space's (yours, or an organization's); what needs you is
// from everywhere.
const { data: userData } = useUserQuery()
const user = computed(() => userData.value?.data)

const period = ref<7 | 30>(7)
const { data, isLoading, isError, error, refetch } = useDashboardSummaryQuery(period)
const d = computed(() => data.value?.data)

// Same list and order as /agents (recently used first), in the same space.
const space = computed(() => d.value ? (d.value.space.org_id ?? 'personal') : undefined)
const { data: agentsData, isLoading: agentsLoading } = useAgentsQuery(computed(() => ({ sort: 'recent' as const, space: space.value })))
const agents = computed(() => agentsData.value?.pages.flatMap(p => p.data) ?? [])

const greeting = computed(() => {
  const hour = new Date().getHours()
  if (hour < 12) return 'Good morning'
  if (hour < 18) return 'Good afternoon'
  return 'Good evening'
})
</script>

<template>
  <UDashboardPanel id="home">
    <template #header>
      <UDashboardNavbar>
        <template #leading>
          <UDashboardSidebarCollapse />
        </template>

        <template #title>
          <div class="min-w-0">
            <p class="text-xs text-toned font-medium">
              {{ greeting }},
            </p>
            <h1 class="text-lg font-semibold leading-tight truncate">
              {{ user?.name || 'Welcome back' }}
            </h1>
          </div>
        </template>

        <template #right>
          <DashboardSpaceSwitch
            v-if="d"
            :org-id="d.space.org_id"
            class="hidden md:flex"
          />
          <UButton
            to="/agents/new"
            size="sm"
            icon="i-lucide-plus"
            class="primary-aa hidden sm:inline-flex"
            label="New agent"
          />
          <NuxtLink
            v-if="d"
            to="/settings/billing"
            class="flex items-center gap-1.5 px-2.5 py-1 rounded-lg border border-default text-xs font-semibold tabular-nums hover:bg-elevated"
            :aria-label="`${formatNumber(d.credits.balance)} credits ${d.space.org_id ? `in ${d.space.name}` : 'of your own'}`"
            data-testid="dashboard-credits"
          >
            <UIcon
              name="i-lucide-coins"
              class="size-3.5 text-toned"
            />
            {{ formatNumber(d.credits.balance) }}
          </NuxtLink>
          <NotificationBell />
        </template>
      </UDashboardNavbar>
    </template>

    <template #body>
      <div class="primary-aa space-y-6">
        <div
          v-if="isLoading"
          class="space-y-4"
          aria-busy="true"
        >
          <USkeleton class="h-24 rounded-xl" />
          <div class="grid grid-cols-1 md:grid-cols-2 gap-4">
            <USkeleton class="h-28 rounded-xl" />
            <USkeleton class="h-28 rounded-xl" />
          </div>
          <USkeleton class="h-64 rounded-xl" />
        </div>

        <UAlert
          v-else-if="isError || !d"
          color="error"
          variant="subtle"
          icon="i-lucide-circle-x"
          title="Couldn't load your dashboard"
          :description="getErrorMessage(error, '')"
          :actions="[{ label: 'Try again', color: 'neutral', variant: 'outline', onClick: () => { refetch() } }]"
        />

        <template v-else>
          <DashboardSpaceSwitch
            :org-id="d.space.org_id"
            class="md:hidden w-full max-w-none"
          />

          <DashboardGettingStarted
            v-if="user"
            :steps="d.getting_started"
            :user-id="user.id"
          />

          <DashboardAttention :items="d.attention" />

          <DashboardNowNext
            :running="d.running"
            :upcoming="d.upcoming"
          />

          <DashboardNumbers
            v-model:period="period"
            :numbers="d.numbers"
            :credits="d.credits"
            :space="d.space"
          />

          <div class="grid grid-cols-1 lg:grid-cols-5 gap-6">
            <div class="lg:col-span-3">
              <DashboardRecentRuns
                :runs="d.recent_runs"
                :is-loading="false"
                :error="false"
              />
            </div>
            <div class="lg:col-span-2">
              <DashboardAgentsList
                :agents="agents"
                :is-loading="agentsLoading"
              />
            </div>
          </div>

          <DashboardRecentActivity v-if="d.space.org_id" />
        </template>
      </div>
    </template>
  </UDashboardPanel>
</template>
