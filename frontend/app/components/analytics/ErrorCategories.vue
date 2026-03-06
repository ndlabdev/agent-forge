<script setup lang="ts">
import type { ErrorCategoryItem } from '~/types/analytics'

const props = defineProps<{
  categories: ErrorCategoryItem[]
  loading: boolean
}>()

const CATEGORY_COLORS: Record<string, string> = {
  timeout: '#fbbf24',
  budget_exceeded: '#f97316',
  step_limit: '#a78bfa',
  rate_limit: '#60a5fa',
  tool_error: '#fb7185',
  other: '#9ca3af'
}

const CATEGORY_LABELS: Record<string, string> = {
  timeout: 'Timeout',
  budget_exceeded: 'Budget Exceeded',
  step_limit: 'Step Limit',
  rate_limit: 'Rate Limited',
  tool_error: 'Tool Error',
  other: 'Other'
}

const CATEGORY_ICONS: Record<string, string> = {
  timeout: 'i-lucide-clock',
  budget_exceeded: 'i-lucide-wallet',
  step_limit: 'i-lucide-list-ordered',
  rate_limit: 'i-lucide-gauge',
  tool_error: 'i-lucide-wrench',
  other: 'i-lucide-circle-help'
}

const totalErrors = computed(() => props.categories.reduce((sum, c) => sum + c.count, 0))

const chartData = computed(() => props.categories.map(c => c.count))
const chartCategories = computed(() =>
  Object.fromEntries(props.categories.map(c => [
    CATEGORY_LABELS[c.category] ?? c.category,
    { name: CATEGORY_LABELS[c.category] ?? c.category, color: CATEGORY_COLORS[c.category] ?? '#94a3b8' }
  ]))
)
</script>

<template>
  <div class="rounded-xl border border-gray-200 dark:border-gray-800 bg-white dark:bg-gray-900">
    <div class="px-5 pt-5">
      <h3 class="text-sm font-semibold">Error Categories</h3>
      <p class="text-xs text-muted mt-0.5">Breakdown by error type</p>
    </div>

    <div class="px-5 pb-5 pt-4">
      <div v-if="loading" class="h-[300px]">
        <USkeleton class="h-full rounded-lg" />
      </div>

      <div v-else-if="categories.length === 0" class="h-[300px] flex flex-col items-center justify-center gap-3">
        <div class="flex items-center justify-center w-12 h-12 rounded-xl bg-gray-100 dark:bg-gray-800">
          <UIcon name="i-lucide-shield-check" class="w-6 h-6 text-muted" />
        </div>
        <p class="text-sm text-muted">No errors to categorize</p>
      </div>

      <div v-else>
        <div class="flex justify-center">
          <DonutChart
            :data="chartData"
            :categories="chartCategories"
            :height="180"
            :radius="2"
            :arc-width="24"
            :pad-angle="0.04"
            hide-legend
            :duration="600"
          />
        </div>

        <div class="mt-5 space-y-2">
          <div
            v-for="cat in categories"
            :key="cat.category"
            class="flex items-center gap-3 rounded-lg px-3 py-2.5 bg-gray-50 dark:bg-gray-800/50"
          >
            <div
              class="flex items-center justify-center w-8 h-8 rounded-lg shrink-0"
              :style="{ backgroundColor: `${CATEGORY_COLORS[cat.category] ?? '#94a3b8'}18` }"
            >
              <UIcon
                :name="CATEGORY_ICONS[cat.category] ?? 'i-lucide-circle'"
                class="w-4 h-4"
                :style="{ color: CATEGORY_COLORS[cat.category] ?? '#94a3b8' }"
              />
            </div>
            <span class="text-sm font-medium flex-1">{{ CATEGORY_LABELS[cat.category] ?? cat.category }}</span>
            <span class="text-sm font-bold tabular-nums">{{ cat.count }}</span>
            <span class="text-xs text-muted tabular-nums w-10 text-right">
              {{ Math.round((cat.count / totalErrors) * 100) }}%
            </span>
          </div>
        </div>
      </div>
    </div>
  </div>
</template>
