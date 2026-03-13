<script setup lang="ts">
import type { ModelUsageItem } from '~/types/analytics'

const { modelLabels, modelColors, modelIcons } = useAIModelMaps()

const props = defineProps<{
  items: ModelUsageItem[]
  loading: boolean
}>()

const chartData = computed(() => props.items.map(m => m.run_count))
const chartCategories = computed(() =>
  Object.fromEntries(props.items.map(m => [
    modelLabels.value[m.model] ?? m.model,
    { name: modelLabels.value[m.model] ?? m.model, color: modelColors.value[m.model] ?? '#94a3b8' }
  ]))
)
const totalRuns = computed(() => props.items.reduce((s, m) => s + m.run_count, 0) || 1)
</script>

<template>
  <div class="rounded-xl border border-default bg-default">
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
        v-if="loading"
        class="h-[300px]"
      >
        <USkeleton class="h-full rounded-lg" />
      </div>

      <div
        v-else-if="items.length === 0"
        class="h-[300px] flex flex-col items-center justify-center gap-3"
      >
        <div class="flex items-center justify-center w-12 h-12 rounded-xl bg-muted/50">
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
            v-for="item in items"
            :key="item.model"
            class="flex items-center gap-3 rounded-lg px-3 py-2.5 bg-muted/30"
          >
            <div
              class="flex items-center justify-center w-8 h-8 rounded-lg shrink-0"
              :style="{ backgroundColor: `${modelColors[item.model] ?? '#94a3b8'}18` }"
            >
              <UIcon
                :name="modelIcons[item.model] ?? 'i-lucide-cpu'"
                class="w-4 h-4"
                :style="{ color: modelColors[item.model] ?? '#94a3b8' }"
              />
            </div>
            <span class="text-sm font-medium flex-1 truncate">{{ modelLabels[item.model] ?? item.model }}</span>
            <span class="text-sm font-bold tabular-nums">{{ item.run_count }}</span>
            <span class="text-xs text-muted tabular-nums w-10 text-right">{{ Math.round((item.run_count / totalRuns) * 100) }}%</span>
          </div>
        </div>
      </div>
    </div>
  </div>
</template>
