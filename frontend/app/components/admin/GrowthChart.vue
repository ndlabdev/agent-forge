<script setup lang="ts">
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
  { key: 'agents', label: 'Agents', icon: 'i-lucide-bot', color: '#d97706' }
]

const activeColor = computed(() => tabs.find(t => t.key === activeTab.value)?.color ?? '#3b82f6')

// One bar per day (ChartDailyBars) — the API sends every day, 0 on quiet ones.
const bars = computed(() => props.growth[activeTab.value].map(d => ({ date: d.date, count: d.count })))

const totalForPeriod = computed(() =>
  props.growth[activeTab.value].reduce((sum, d) => sum + d.count, 0)
)

const series = computed(() => [{ key: 'count', name: tabs.find(t => t.key === activeTab.value)?.label ?? '', color: activeColor.value }])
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
        <UButton
          v-for="tab in tabs"
          :key="tab.key"
          :icon="tab.icon"
          size="xs"
          :variant="activeTab === tab.key ? 'solid' : 'ghost'"
          color="neutral"
          :class="activeTab === tab.key
            ? 'shadow-sm'
            : 'text-muted'"
          @click="activeTab = tab.key"
        >
          {{ tab.label }}
        </UButton>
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
        v-else-if="totalForPeriod === 0"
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
      <ChartDailyBars
        v-else
        :daily="bars"
        :series="series"
        :height="240"
      />
    </div>
  </div>
</template>
