<script setup lang="ts">
import { CurveType } from '@unovis/ts'
import type { AdminGrowthData } from '~/types/admin'
import type { GrowthTabKey } from '~/types/ui'

const props = defineProps<{
  growth: AdminGrowthData
  loading: boolean
}>()

const activeTab = ref<GrowthTabKey>('users')

const tabs: { key: GrowthTabKey, label: string, icon: string, color: string }[] = [
  { key: 'users', label: 'Users', icon: 'i-lucide-users', color: '#3b82f6' },
  { key: 'runs', label: 'Runs', icon: 'i-lucide-play-circle', color: '#8b5cf6' },
  { key: 'agents', label: 'Agents', icon: 'i-lucide-bot', color: '#f59e0b' }
]

const activeColor = computed(() => tabs.find(t => t.key === activeTab.value)?.color ?? '#3b82f6')

const chartData = computed(() => {
  const raw = props.growth[activeTab.value]
  if (!raw.length) return []
  return raw.map(d => ({
    date: formatShortDate(d.date),
    count: d.count
  }))
})

const totalForPeriod = computed(() =>
  props.growth[activeTab.value].reduce((sum, d) => sum + d.count, 0)
)

const categories = computed(() => ({
  count: { name: tabs.find(t => t.key === activeTab.value)?.label ?? '', color: activeColor.value }
}))
</script>

<template>
  <div class="rounded-xl border border-default bg-default">
    <div class="flex items-center justify-between px-5 pt-5 pb-1">
      <div>
        <h3 class="text-sm font-semibold">
          Growth (30 days)
        </h3>
        <p class="text-xs text-muted mt-0.5">
          <span class="font-semibold text-foreground tabular-nums">{{ formatNumber(totalForPeriod) }}</span> total new {{ activeTab }}
        </p>
      </div>

      <div class="flex items-center gap-1 rounded-lg bg-elevated/50 p-0.5">
        <button
          v-for="tab in tabs"
          :key="tab.key"
          class="flex items-center gap-1.5 rounded-md px-2.5 py-1.5 text-xs font-medium transition-colors"
          :class="activeTab === tab.key
            ? 'bg-default text-foreground shadow-sm'
            : 'text-muted hover:text-foreground'"
          @click="activeTab = tab.key"
        >
          <UIcon
            :name="tab.icon"
            class="size-3.5"
          />
          {{ tab.label }}
        </button>
      </div>
    </div>

    <div class="px-5 pb-5 pt-3">
      <div
        v-if="loading"
        class="h-[240px]"
      >
        <USkeleton class="h-full rounded-lg" />
      </div>

      <div
        v-else-if="chartData.length === 0"
        class="h-[240px] flex flex-col items-center justify-center gap-3"
      >
        <div class="flex items-center justify-center size-12 rounded-xl bg-muted/50">
          <UIcon
            name="i-lucide-bar-chart-3"
            class="size-6 text-muted"
          />
        </div>
        <p class="text-sm text-muted">
          No data in this period
        </p>
      </div>

      <AreaChart
        v-else
        :data="chartData"
        :categories="categories"
        :y-axis="['count']"
        x-axis="date"
        :height="240"
        hide-legend
        y-grid-line
        :x-num-ticks="8"
        :duration="600"
        :curve-type="CurveType.MonotoneX"
      />
    </div>
  </div>
</template>
