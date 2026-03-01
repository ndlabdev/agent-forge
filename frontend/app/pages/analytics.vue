<script setup lang="ts">
import type { AnalyticsPeriod } from '~/types/analytics'
import { useAnalyticsOverviewQuery } from '~/queries/useAnalytics'

definePageMeta({ middleware: 'auth' })

const period = ref<AnalyticsPeriod>(30)

const { data, isLoading } = useAnalyticsOverviewQuery(period)
const overview = computed(() => data.value?.data)

const periodOptions: { label: string, value: AnalyticsPeriod }[] = [
  { label: '7D', value: 7 },
  { label: '30D', value: 30 },
  { label: '90D', value: 90 }
]

// ── Stat cards ──────────────────────────────────────────────────────
const statCards = computed(() => [
  {
    label: 'Total Runs',
    value: overview.value?.total_runs ?? 0,
    icon: 'i-lucide-play-circle',
    iconBg: 'bg-blue-100 dark:bg-blue-900/30',
    iconColor: 'text-blue-600 dark:text-blue-400'
  },
  {
    label: 'Tokens Used',
    value: formatNumber(overview.value?.total_tokens ?? 0),
    icon: 'i-lucide-cpu',
    iconBg: 'bg-violet-100 dark:bg-violet-900/30',
    iconColor: 'text-violet-600 dark:text-violet-400'
  },
  {
    label: 'Credits Spent',
    value: overview.value?.total_credits_used ?? 0,
    icon: 'i-lucide-coins',
    iconBg: 'bg-amber-100 dark:bg-amber-900/30',
    iconColor: 'text-amber-600 dark:text-amber-400'
  },
  {
    label: 'Avg Duration',
    value: formatDuration(overview.value?.avg_duration_ms ?? null),
    icon: 'i-lucide-timer',
    iconBg: 'bg-emerald-100 dark:bg-emerald-900/30',
    iconColor: 'text-emerald-600 dark:text-emerald-400'
  }
])

// ── Area chart (daily runs) ─────────────────────────────────────────
const areaChartData = computed(() =>
  (overview.value?.daily_runs ?? []).map(d => ({
    date: shortDate(d.date),
    runs: d.run_count
  }))
)
const areaCategories = { runs: { name: 'Runs', color: '#818cf8' } }
function areaTooltipTitle(d: Record<string, unknown>): string {
  return String(d.date ?? '')
}

// ── Model usage donut ───────────────────────────────────────────────
const modelUsage = computed(() => overview.value?.model_usage ?? [])
const totalModelRuns = computed(() => modelUsage.value.reduce((s, m) => s + m.run_count, 0) || 1)

const MODEL_COLORS: Record<string, string> = {
  'claude-haiku-4-5-20251001': '#34d399',
  'claude-sonnet-4-6': '#60a5fa',
  'claude-opus-4-6': '#c084fc'
}

const MODEL_ICONS: Record<string, string> = {
  'claude-haiku-4-5-20251001': 'i-lucide-zap',
  'claude-sonnet-4-6': 'i-lucide-brain',
  'claude-opus-4-6': 'i-lucide-sparkles'
}

const modelDonutData = computed(() => modelUsage.value.map(m => m.run_count))
const modelDonutCategories = computed(() => {
  const cats: Record<string, { name: string, color: string }> = {}
  modelUsage.value.forEach((m) => {
    cats[MODEL_LABELS[m.model] ?? m.model] = {
      name: MODEL_LABELS[m.model] ?? m.model,
      color: MODEL_COLORS[m.model] ?? '#94a3b8'
    }
  })
  return cats
})

// ── Status donut ────────────────────────────────────────────────────
const STATUS_COLORS: Record<string, string> = {
  success: '#34d399',
  error: '#f87171',
  timeout: '#fbbf24',
  running: '#60a5fa',
  pending: '#9ca3af'
}

const STATUS_LABELS: Record<string, string> = {
  success: 'Success',
  error: 'Error',
  timeout: 'Timeout',
  running: 'Running',
  pending: 'Pending'
}

const STATUS_ICONS: Record<string, string> = {
  success: 'i-lucide-check-circle',
  error: 'i-lucide-x-circle',
  timeout: 'i-lucide-clock',
  running: 'i-lucide-loader',
  pending: 'i-lucide-circle-dashed'
}

const statusEntries = computed(() => {
  if (!overview.value?.status_counts) return []
  const counts = overview.value.status_counts
  const total = overview.value.total_runs || 1
  return (['success', 'error', 'timeout', 'pending', 'running'] as const)
    .filter(key => counts[key] > 0)
    .map(key => ({ key, count: counts[key], pct: Math.round((counts[key] / total) * 100) }))
})

const statusDonutData = computed(() => statusEntries.value.map(e => e.count))
const statusDonutCategories = computed(() => {
  const cats: Record<string, { name: string, color: string }> = {}
  statusEntries.value.forEach((e) => {
    cats[STATUS_LABELS[e.key] ?? e.key] = {
      name: STATUS_LABELS[e.key] ?? e.key,
      color: STATUS_COLORS[e.key] ?? '#94a3b8'
    }
  })
  return cats
})

// ── Top agents ──────────────────────────────────────────────────────
const topAgents = computed(() => overview.value?.top_agents ?? [])

// ── Derived ─────────────────────────────────────────────────────────
const successRate = computed(() => {
  if (!overview.value?.total_runs) return null
  const s = overview.value.status_counts?.success ?? 0
  return Math.round((s / overview.value.total_runs) * 100)
})

// ── Helpers ─────────────────────────────────────────────────────────
function formatNumber(n: number): string {
  if (n >= 1_000_000) return `${(n / 1_000_000).toFixed(1)}M`
  if (n >= 1_000) return `${(n / 1_000).toFixed(1)}K`
  return String(n)
}

function shortDate(iso: string): string {
  return new Date(iso).toLocaleDateString('en-US', { month: 'short', day: 'numeric' })
}

function successRateColor(rate: number): string {
  if (rate >= 0.8) return 'text-emerald-600 dark:text-emerald-400'
  if (rate >= 0.5) return 'text-amber-600 dark:text-amber-400'
  return 'text-red-600 dark:text-red-400'
}

function successRateBg(rate: number): string {
  if (rate >= 80) return 'bg-emerald-500'
  if (rate >= 50) return 'bg-amber-500'
  return 'bg-red-500'
}
</script>

<template>
  <UDashboardPanel id="analytics">
    <template #header>
      <UDashboardNavbar title="Analytics">
        <template #leading>
          <UDashboardSidebarCollapse />
        </template>
        <template #right>
          <div class="flex items-center gap-0.5 rounded-lg bg-gray-100 dark:bg-gray-800 p-0.5">
            <button
              v-for="opt in periodOptions"
              :key="opt.value"
              class="px-3 py-1.5 text-xs font-semibold rounded-md transition-all cursor-pointer"
              :class="period === opt.value
                ? 'bg-white dark:bg-gray-700 text-gray-900 dark:text-white shadow-sm'
                : 'text-gray-500 dark:text-gray-400 hover:text-gray-700 dark:hover:text-gray-300'"
              @click="period = opt.value"
            >
              {{ opt.label }}
            </button>
          </div>
        </template>
      </UDashboardNavbar>
    </template>

    <template #body>
      <div class="max-w-5xl space-y-6 sm:space-y-8">
        <!-- Hero Banner -->
        <div class="relative overflow-hidden rounded-2xl bg-linear-to-br from-indigo-500 to-purple-600 dark:from-indigo-700 dark:to-purple-800 p-6 sm:p-8">
          <div class="absolute -top-10 -right-10 w-40 h-40 bg-white/10 rounded-full blur-2xl" />
          <div class="absolute bottom-0 left-1/3 w-32 h-32 bg-white/5 rounded-full blur-xl" />

          <div class="relative z-10 flex flex-col sm:flex-row sm:items-end justify-between gap-4">
            <div>
              <p class="text-sm font-medium text-white/70">
                Usage Overview
              </p>
              <div class="flex items-baseline gap-3 mt-2">
                <span class="text-4xl sm:text-5xl font-bold text-white tabular-nums">
                  {{ isLoading ? '\u2014' : overview?.total_runs ?? 0 }}
                </span>
                <span class="text-base sm:text-lg text-white/60">total runs</span>
              </div>
              <p class="text-sm text-white/50 mt-1">
                in the last {{ period }} days
              </p>
            </div>
            <div
              v-if="!isLoading && successRate !== null"
              class="flex items-center gap-3 bg-white/10 backdrop-blur-sm rounded-xl px-4 py-3"
            >
              <div class="flex items-center justify-center w-10 h-10 rounded-lg bg-white/20">
                <UIcon
                  name="i-lucide-trending-up"
                  class="w-5 h-5 text-white"
                />
              </div>
              <div>
                <p class="text-2xl font-bold text-white tabular-nums">
                  {{ successRate }}%
                </p>
                <p class="text-xs text-white/60">
                  success rate
                </p>
              </div>
            </div>
          </div>
        </div>

        <!-- Stat Cards -->
        <div
          v-if="isLoading"
          class="grid grid-cols-2 sm:grid-cols-4 gap-3 sm:gap-4"
        >
          <USkeleton
            v-for="i in 4"
            :key="i"
            class="h-20 rounded-xl"
          />
        </div>
        <DashboardStatsGrid
          v-else
          :stats="statCards"
        />

        <!-- ═══ Area Chart: Runs per Day ═══ -->
        <div class="rounded-xl border border-gray-200 dark:border-gray-800 bg-white dark:bg-gray-900">
          <div class="flex items-center justify-between px-5 pt-5">
            <div>
              <h3 class="text-sm font-semibold">
                Runs per Day
              </h3>
              <p class="text-xs text-muted mt-0.5">
                Daily run activity over the selected period
              </p>
            </div>
          </div>

          <div class="px-5 pb-5 pt-4">
            <div
              v-if="isLoading"
              class="h-[260px]"
            >
              <USkeleton class="h-full rounded-lg" />
            </div>

            <div
              v-else-if="overview?.total_runs === 0"
              class="h-[260px] flex flex-col items-center justify-center gap-3"
            >
              <div class="flex items-center justify-center w-12 h-12 rounded-xl bg-gray-100 dark:bg-gray-800">
                <UIcon
                  name="i-lucide-bar-chart-3"
                  class="w-6 h-6 text-muted"
                />
              </div>
              <p class="text-sm text-muted">
                No runs in this period
              </p>
            </div>

            <AreaChart
              v-else
              :data="areaChartData"
              :categories="areaCategories"
              :y-axis="['runs']"
              x-axis="date"
              :height="260"
              hide-legend
              y-grid-line
              :x-num-ticks="period === 7 ? 7 : period === 30 ? 8 : 6"
              :duration="600"
              curve-type="monotoneX"
              :tooltip-title-formatter="areaTooltipTitle"
            />
          </div>
        </div>

        <!-- ═══ Two Column: Model Usage + Status ═══ -->
        <div class="grid grid-cols-1 lg:grid-cols-2 gap-4 sm:gap-6">
          <!-- Model Usage -->
          <div class="rounded-xl border border-gray-200 dark:border-gray-800 bg-white dark:bg-gray-900">
            <div class="px-5 pt-5">
              <h3 class="text-sm font-semibold">
                Model Usage
              </h3>
              <p class="text-xs text-muted mt-0.5">
                Distribution by AI model
              </p>
            </div>

            <div class="px-5 pb-5 pt-4">
              <div
                v-if="isLoading"
                class="h-[300px]"
              >
                <USkeleton class="h-full rounded-lg" />
              </div>

              <div
                v-else-if="modelUsage.length === 0"
                class="h-[300px] flex flex-col items-center justify-center gap-3"
              >
                <div class="flex items-center justify-center w-12 h-12 rounded-xl bg-gray-100 dark:bg-gray-800">
                  <UIcon
                    name="i-lucide-pie-chart"
                    class="w-6 h-6 text-muted"
                  />
                </div>
                <p class="text-sm text-muted">
                  No data available
                </p>
              </div>

              <div v-else>
                <div class="flex justify-center">
                  <DonutChart
                    :data="modelDonutData"
                    :categories="modelDonutCategories"
                    :height="180"
                    :radius="2"
                    :arc-width="24"
                    :pad-angle="0.04"
                    hide-legend
                    :duration="600"
                  />
                </div>

                <!-- Legend list -->
                <div class="mt-5 space-y-2">
                  <div
                    v-for="item in modelUsage"
                    :key="item.model"
                    class="flex items-center gap-3 rounded-lg px-3 py-2.5 bg-gray-50 dark:bg-gray-800/50"
                  >
                    <div
                      class="flex items-center justify-center w-8 h-8 rounded-lg shrink-0"
                      :style="{ backgroundColor: `${MODEL_COLORS[item.model] ?? '#94a3b8'}18` }"
                    >
                      <UIcon
                        :name="MODEL_ICONS[item.model] ?? 'i-lucide-cpu'"
                        class="w-4 h-4"
                        :style="{ color: MODEL_COLORS[item.model] ?? '#94a3b8' }"
                      />
                    </div>
                    <span class="text-sm font-medium flex-1 truncate">{{ MODEL_LABELS[item.model] ?? item.model }}</span>
                    <span class="text-sm font-bold tabular-nums">{{ item.run_count }}</span>
                    <span class="text-xs text-muted tabular-nums w-10 text-right">{{ Math.round((item.run_count / totalModelRuns) * 100) }}%</span>
                  </div>
                </div>
              </div>
            </div>
          </div>

          <!-- Status Distribution -->
          <div class="rounded-xl border border-gray-200 dark:border-gray-800 bg-white dark:bg-gray-900">
            <div class="px-5 pt-5">
              <h3 class="text-sm font-semibold">
                Status Distribution
              </h3>
              <p class="text-xs text-muted mt-0.5">
                Outcomes of your agent runs
              </p>
            </div>

            <div class="px-5 pb-5 pt-4">
              <div
                v-if="isLoading"
                class="h-[300px]"
              >
                <USkeleton class="h-full rounded-lg" />
              </div>

              <div
                v-else-if="statusEntries.length === 0"
                class="h-[300px] flex flex-col items-center justify-center gap-3"
              >
                <div class="flex items-center justify-center w-12 h-12 rounded-xl bg-gray-100 dark:bg-gray-800">
                  <UIcon
                    name="i-lucide-pie-chart"
                    class="w-6 h-6 text-muted"
                  />
                </div>
                <p class="text-sm text-muted">
                  No data available
                </p>
              </div>

              <div v-else>
                <div class="flex justify-center">
                  <DonutChart
                    :data="statusDonutData"
                    :categories="statusDonutCategories"
                    :height="180"
                    :radius="2"
                    :arc-width="24"
                    :pad-angle="0.04"
                    hide-legend
                    :duration="600"
                  />
                </div>

                <!-- Legend list -->
                <div class="mt-5 space-y-2">
                  <div
                    v-for="entry in statusEntries"
                    :key="entry.key"
                    class="flex items-center gap-3 rounded-lg px-3 py-2.5 bg-gray-50 dark:bg-gray-800/50"
                  >
                    <div
                      class="flex items-center justify-center w-8 h-8 rounded-lg shrink-0"
                      :style="{ backgroundColor: `${STATUS_COLORS[entry.key] ?? '#94a3b8'}18` }"
                    >
                      <UIcon
                        :name="STATUS_ICONS[entry.key] ?? 'i-lucide-circle'"
                        class="w-4 h-4"
                        :style="{ color: STATUS_COLORS[entry.key] ?? '#94a3b8' }"
                      />
                    </div>
                    <span class="text-sm font-medium flex-1">{{ STATUS_LABELS[entry.key] ?? entry.key }}</span>
                    <span class="text-sm font-bold tabular-nums">{{ entry.count }}</span>
                    <span class="text-xs text-muted tabular-nums w-10 text-right">{{ entry.pct }}%</span>
                  </div>
                </div>
              </div>
            </div>
          </div>
        </div>

        <!-- ═══ Top Agents ═══ -->
        <div class="rounded-xl border border-gray-200 dark:border-gray-800 bg-white dark:bg-gray-900">
          <div class="flex items-center justify-between px-5 pt-5">
            <div>
              <h3 class="text-sm font-semibold">
                Top Agents
              </h3>
              <p class="text-xs text-muted mt-0.5">
                Most active agents by run count
              </p>
            </div>
            <UButton
              to="/agents"
              size="xs"
              variant="ghost"
              color="neutral"
              trailing-icon="i-lucide-arrow-right"
            >
              View all
            </UButton>
          </div>

          <div class="px-5 pb-5 pt-2">
            <div v-if="isLoading">
              <USkeleton
                v-for="i in 5"
                :key="i"
                class="h-16 rounded-lg mb-2"
              />
            </div>

            <div
              v-else-if="topAgents.length === 0"
              class="py-8 flex flex-col items-center justify-center gap-3"
            >
              <div class="flex items-center justify-center w-12 h-12 rounded-xl bg-gray-100 dark:bg-gray-800">
                <UIcon
                  name="i-lucide-bot"
                  class="w-6 h-6 text-muted"
                />
              </div>
              <p class="text-sm text-muted">
                No agents used in this period
              </p>
            </div>

            <div
              v-else
              class="space-y-1"
            >
              <NuxtLink
                v-for="(agent, idx) in topAgents"
                :key="agent.agent_id"
                :to="`/agents/${agent.agent_id}`"
                class="flex items-center gap-3 sm:gap-4 py-3 px-3 rounded-lg hover:bg-gray-50 dark:hover:bg-gray-800/60 transition-colors group"
              >
                <!-- Rank -->
                <div
                  class="flex items-center justify-center w-7 h-7 rounded-md text-xs font-bold shrink-0"
                  :class="idx === 0
                    ? 'bg-amber-100 dark:bg-amber-900/30 text-amber-700 dark:text-amber-400'
                    : idx === 1
                      ? 'bg-gray-200 dark:bg-gray-700 text-gray-600 dark:text-gray-300'
                      : idx === 2
                        ? 'bg-orange-100 dark:bg-orange-900/30 text-orange-700 dark:text-orange-400'
                        : 'bg-gray-100 dark:bg-gray-800 text-muted'"
                >
                  {{ idx + 1 }}
                </div>

                <!-- Agent icon -->
                <div class="flex items-center justify-center w-9 h-9 rounded-lg bg-primary-50 dark:bg-primary-950/50 shrink-0 group-hover:bg-primary-100 dark:group-hover:bg-primary-900/50 transition-colors">
                  <UIcon
                    name="i-lucide-bot"
                    class="w-4.5 h-4.5 text-primary"
                  />
                </div>

                <!-- Info -->
                <div class="flex-1 min-w-0">
                  <p class="text-sm font-medium truncate group-hover:text-primary transition-colors">
                    {{ agent.agent_name }}
                  </p>
                  <p class="text-xs text-muted mt-0.5">
                    {{ agent.run_count }} runs
                  </p>
                </div>

                <!-- Success rate bar (desktop) -->
                <div class="hidden sm:flex items-center gap-3 shrink-0">
                  <div class="w-20 h-1.5 rounded-full bg-gray-100 dark:bg-gray-800 overflow-hidden">
                    <div
                      class="h-full rounded-full transition-all duration-500"
                      :class="successRateBg(Math.round(agent.success_rate * 100))"
                      :style="{ width: `${Math.round(agent.success_rate * 100)}%` }"
                    />
                  </div>
                  <p
                    class="text-sm font-semibold tabular-nums w-12 text-right"
                    :class="successRateColor(agent.success_rate)"
                  >
                    {{ Math.round(agent.success_rate * 100) }}%
                  </p>
                </div>

                <!-- Success rate (mobile) -->
                <p
                  class="sm:hidden text-sm font-semibold tabular-nums"
                  :class="successRateColor(agent.success_rate)"
                >
                  {{ Math.round(agent.success_rate * 100) }}%
                </p>
              </NuxtLink>
            </div>
          </div>
        </div>
      </div>
    </template>
  </UDashboardPanel>
</template>
