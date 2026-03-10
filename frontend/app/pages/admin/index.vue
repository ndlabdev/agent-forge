<script setup lang="ts">
import { useAdminOverviewQuery, useAdminGrowthQuery } from '~/queries/useAdmin'

definePageMeta({ layout: 'admin', middleware: 'admin' })

const { data: overviewData, isLoading } = useAdminOverviewQuery()
const overview = computed(() => overviewData.value?.data)

const { data: growthData, isLoading: growthLoading } = useAdminGrowthQuery(30)
const growth = computed(() => growthData.value?.data)
</script>

<template>
  <UDashboardPanel id="admin-dashboard">
    <template #header>
      <UDashboardNavbar title="Overview">
        <template #leading>
          <UDashboardSidebarCollapse />
        </template>
      </UDashboardNavbar>
    </template>

    <template #body>
      <div class="space-y-6">
        <!-- Stats Grid -->
        <template v-if="isLoading">
          <div class="grid grid-cols-2 lg:grid-cols-4 gap-3">
            <USkeleton
              v-for="i in 8"
              :key="i"
              class="h-28 rounded-xl"
            />
          </div>
        </template>

        <AdminStatsGrid
          v-else-if="overview"
          :overview="overview"
        />

        <!-- Growth Chart -->
        <AdminGrowthChart
          v-if="growth || growthLoading"
          :growth="growth ?? { users: [], runs: [], agents: [] }"
          :loading="growthLoading"
        />

        <!-- Quick Actions -->
        <AdminQuickLinks />
      </div>
    </template>
  </UDashboardPanel>
</template>
