<script setup lang="ts">
import type { AdminOverview } from '~/types/admin'

defineProps<{
  overview: AdminOverview
}>()

type StatColor = 'blue' | 'green' | 'amber' | 'violet' | 'rose' | 'cyan'

interface StatItem {
  label: string
  value: string
  icon: string
  color: StatColor
  change: number | null
  suffix?: string
}

const colorMap: Record<StatColor, { bg: string, icon: string }> = {
  blue: { bg: 'bg-blue-50 dark:bg-blue-950/40', icon: 'text-blue-600 dark:text-blue-400' },
  green: { bg: 'bg-green-50 dark:bg-green-950/40', icon: 'text-green-600 dark:text-green-400' },
  amber: { bg: 'bg-amber-50 dark:bg-amber-950/40', icon: 'text-amber-600 dark:text-amber-400' },
  violet: { bg: 'bg-violet-50 dark:bg-violet-950/40', icon: 'text-violet-600 dark:text-violet-400' },
  rose: { bg: 'bg-rose-50 dark:bg-rose-950/40', icon: 'text-rose-600 dark:text-rose-400' },
  cyan: { bg: 'bg-cyan-50 dark:bg-cyan-950/40', icon: 'text-cyan-600 dark:text-cyan-400' }
}
</script>

<template>
  <div class="grid grid-cols-2 lg:grid-cols-4 gap-3">
    <div
      v-for="stat in ([
        { label: 'Total Users', value: formatNumber(overview.total_users), icon: 'i-lucide-users', color: 'blue' as StatColor, change: null },
        { label: 'Active (24h)', value: formatNumber(overview.active_users_24h), icon: 'i-lucide-activity', color: 'green' as StatColor, change: overview.active_users_24h_change, suffix: 'vs prev 24h' },
        { label: 'New Users (7d)', value: formatNumber(overview.new_users_7d), icon: 'i-lucide-user-plus', color: 'cyan' as StatColor, change: overview.new_users_7d_change, suffix: 'vs prev week' },
        { label: 'Runs Today', value: formatNumber(overview.total_runs_today), icon: 'i-lucide-play-circle', color: 'violet' as StatColor, change: overview.total_runs_today_change, suffix: 'vs yesterday' },
        { label: 'Credits Used', value: formatNumber(overview.credits_consumed_today), icon: 'i-lucide-coins', color: 'amber' as StatColor, change: overview.credits_consumed_today_change, suffix: 'vs yesterday' },
        { label: 'Revenue Today', value: `$${overview.revenue_today.toFixed(2)}`, icon: 'i-lucide-dollar-sign', color: 'green' as StatColor, change: overview.revenue_today_change, suffix: 'vs yesterday' },
        { label: 'Error Rate', value: `${(overview.error_rate_today * 100).toFixed(1)}%`, icon: 'i-lucide-alert-triangle', color: 'rose' as StatColor, change: null },
        { label: 'Platform', value: `${formatNumber(overview.total_agents)} agents · ${formatNumber(overview.total_orgs)} orgs`, icon: 'i-lucide-server', color: 'blue' as StatColor, change: null }
      ] as StatItem[])"
      :key="stat.label"
      class="rounded-xl border border-default bg-default p-4 transition-shadow hover:shadow-sm"
    >
      <div class="flex items-center justify-between mb-3">
        <p class="text-xs font-medium text-muted truncate">
          {{ stat.label }}
        </p>
        <div
          class="flex items-center justify-center size-8 rounded-lg shrink-0"
          :class="colorMap[stat.color].bg"
        >
          <UIcon
            :name="stat.icon"
            class="size-4"
            :class="colorMap[stat.color].icon"
          />
        </div>
      </div>

      <p class="text-xl font-bold tabular-nums truncate">
        {{ stat.value }}
      </p>

      <p
        v-if="stat.change != null"
        class="text-xs mt-1.5 tabular-nums flex items-center gap-1"
        :class="stat.change > 0 ? 'text-green-600 dark:text-green-400' : stat.change < 0 ? 'text-red-500 dark:text-red-400' : 'text-muted'"
      >
        <UIcon
          v-if="stat.change !== 0"
          :name="stat.change > 0 ? 'i-lucide-trending-up' : 'i-lucide-trending-down'"
          class="size-3.5"
        />
        <span>{{ stat.change > 0 ? '+' : '' }}{{ stat.change }}%</span>
        <span
          v-if="stat.suffix"
          class="text-muted"
        >{{ stat.suffix }}</span>
      </p>
      <p
        v-else-if="!stat.suffix"
        class="text-xs mt-1.5 text-muted"
      >
        All time
      </p>
    </div>
  </div>
</template>
