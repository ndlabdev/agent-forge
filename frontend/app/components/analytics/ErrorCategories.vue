<script setup lang="ts">
import type { ErrorCategoryItem } from '~/types/analytics'
import { ERROR_CATEGORY_COLORS, ERROR_CATEGORY_ICONS, ERROR_CATEGORY_LABELS } from '~/utils/constants'

const props = defineProps<{
  categories: ErrorCategoryItem[]
  loading: boolean
}>()

const totalErrors = computed(() => props.categories.reduce((sum, c) => sum + c.count, 0))

const chartData = computed(() => props.categories.map(c => c.count))
const chartCategories = computed(() =>
  Object.fromEntries(props.categories.map(c => [
    ERROR_CATEGORY_LABELS[c.category] ?? c.category,
    { name: ERROR_CATEGORY_LABELS[c.category] ?? c.category, color: ERROR_CATEGORY_COLORS[c.category] ?? '#94a3b8' }
  ]))
)
</script>

<template>
  <div class="rounded-xl border border-default bg-default">
    <div class="px-5 pt-5">
      <h3 class="text-sm font-semibold">
        Error Categories
      </h3>
      <p class="text-xs text-muted mt-0.5">
        Breakdown by error type
      </p>
    </div>

    <div class="px-5 pb-5 pt-4">
      <div
        v-if="loading"
        class="h-[300px]"
      >
        <USkeleton class="h-full rounded-lg" />
      </div>

      <div
        v-else-if="categories.length === 0"
        class="h-[300px] flex flex-col items-center justify-center gap-3"
      >
        <div class="flex items-center justify-center w-12 h-12 rounded-xl bg-muted/50">
          <UIcon
            name="i-lucide-shield-check"
            class="w-6 h-6 text-muted"
          />
        </div>
        <p class="text-sm text-muted">
          No errors to categorize
        </p>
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
            class="flex items-center gap-3 rounded-lg px-3 py-2.5 bg-muted/30"
          >
            <div
              class="flex items-center justify-center w-8 h-8 rounded-lg shrink-0"
              :style="{ backgroundColor: `${ERROR_CATEGORY_COLORS[cat.category] ?? '#94a3b8'}18` }"
            >
              <UIcon
                :name="ERROR_CATEGORY_ICONS[cat.category] ?? 'i-lucide-circle'"
                class="w-4 h-4"
                :style="{ color: ERROR_CATEGORY_COLORS[cat.category] ?? '#94a3b8' }"
              />
            </div>
            <span class="text-sm font-medium flex-1">{{ ERROR_CATEGORY_LABELS[cat.category] ?? cat.category }}</span>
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
