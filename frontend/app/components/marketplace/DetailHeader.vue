<script setup lang="ts">
import type { MarketplaceAgentOut } from '~/types/agent'

const props = defineProps<{
  agent: MarketplaceAgentOut
}>()

const { modelLabels } = useAIModelMaps()
const { toolLabels: toolLabelMap } = useToolMaps()

// success_rate is already 0–100 (marketplace API returns float(agent.success_rate)).
const successPercent = computed(() => Math.round(props.agent.success_rate))
</script>

<template>
  <div class="rounded-2xl border border-gray-200 dark:border-gray-800 bg-white dark:bg-gray-900 overflow-hidden">
    <!-- Top gradient bar -->
    <div class="h-1.5 bg-linear-to-r from-primary-400 via-primary-500 to-primary-600" />

    <div class="p-6 space-y-5">
      <div class="flex flex-col sm:flex-row items-start gap-4">
        <div class="flex items-center justify-center w-14 h-14 rounded-2xl bg-linear-to-br from-primary-50 to-primary-100 dark:from-primary-950 dark:to-primary-900 shrink-0 ring-1 ring-primary-200/50 dark:ring-primary-800/50">
          <UIcon
            name="i-lucide-bot"
            class="w-7 h-7 text-primary-500"
          />
        </div>

        <div class="flex-1 min-w-0">
          <h1 class="text-xl font-bold">
            {{ agent.name }}
          </h1>
          <p class="text-sm text-muted mt-0.5">
            by {{ agent.creator_name }}
          </p>

          <div class="flex flex-wrap items-center gap-3 mt-3">
            <UBadge
              v-if="agent.step_count"
              color="primary"
              variant="subtle"
              icon="i-lucide-list-checks"
            >
              {{ agent.step_count }} steps
            </UBadge>
            <UBadge
              v-else
              :color="getModelColor(agent.model_preference)"
              variant="subtle"
            >
              {{ modelLabels[agent.model_preference] ?? agent.model_preference }}
            </UBadge>

            <div
              v-if="agent.review_count > 0"
              class="flex items-center gap-1.5"
            >
              <MarketplaceStarRating
                :model-value="agent.avg_rating"
                readonly
                size="sm"
              />
              <span class="text-sm font-medium">
                {{ agent.avg_rating.toFixed(1) }}
              </span>
              <span class="text-xs text-muted">
                ({{ agent.review_count }} {{ agent.review_count === 1 ? 'review' : 'reviews' }})
              </span>
            </div>
            <span
              v-else
              class="text-xs text-muted"
            >No reviews yet</span>
          </div>
        </div>
      </div>

      <p
        v-if="agent.description"
        class="text-sm text-muted leading-relaxed"
      >
        {{ agent.description }}
      </p>

      <!-- Stats grid -->
      <div class="grid grid-cols-2 sm:grid-cols-4 gap-3">
        <div class="flex items-center gap-2.5 p-3 rounded-xl bg-gray-50 dark:bg-gray-800/50">
          <div class="flex items-center justify-center w-8 h-8 rounded-lg bg-blue-50 dark:bg-blue-950">
            <UIcon
              name="i-lucide-copy"
              class="w-4 h-4 text-blue-500"
            />
          </div>
          <div>
            <p class="text-sm font-semibold">
              {{ formatNumber(agent.clone_count) }}
            </p>
            <p class="text-[11px] text-muted">
              Clones
            </p>
          </div>
        </div>
        <div class="flex items-center gap-2.5 p-3 rounded-xl bg-gray-50 dark:bg-gray-800/50">
          <div class="flex items-center justify-center w-8 h-8 rounded-lg bg-violet-50 dark:bg-violet-950">
            <UIcon
              name="i-lucide-play"
              class="w-4 h-4 text-violet-500"
            />
          </div>
          <div>
            <p class="text-sm font-semibold">
              {{ formatNumber(agent.total_runs) }}
            </p>
            <p class="text-[11px] text-muted">
              Runs
            </p>
          </div>
        </div>
        <div class="flex items-center gap-2.5 p-3 rounded-xl bg-gray-50 dark:bg-gray-800/50">
          <div class="flex items-center justify-center w-8 h-8 rounded-lg bg-emerald-50 dark:bg-emerald-950">
            <UIcon
              name="i-lucide-check-circle"
              class="w-4 h-4 text-emerald-500"
            />
          </div>
          <div>
            <p
              class="text-sm font-semibold"
              :class="getSuccessRateColor(successPercent)"
            >
              {{ successPercent }}%
            </p>
            <p class="text-[11px] text-muted">
              Success
            </p>
          </div>
        </div>
        <div class="flex items-center gap-2.5 p-3 rounded-xl bg-gray-50 dark:bg-gray-800/50">
          <div class="flex items-center justify-center w-8 h-8 rounded-lg bg-amber-50 dark:bg-amber-950">
            <UIcon
              name="i-lucide-star"
              class="w-4 h-4 text-amber-500"
            />
          </div>
          <div>
            <p class="text-sm font-semibold">
              {{ agent.avg_rating.toFixed(1) }}
            </p>
            <p class="text-[11px] text-muted">
              Rating
            </p>
          </div>
        </div>
      </div>

      <!-- Tools -->
      <div v-if="agent.tools.length > 0">
        <p class="text-xs font-medium text-muted mb-2">
          Tools
        </p>
        <div class="flex flex-wrap gap-2">
          <span
            v-for="tool in agent.tools"
            :key="tool"
            class="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-lg bg-gray-50 dark:bg-gray-800/80 text-xs font-medium ring-1 ring-gray-200/60 dark:ring-gray-700/60"
          >
            <UIcon
              name="i-lucide-wrench"
              class="w-3 h-3 text-muted"
            />
            {{ toolLabelMap[tool] ?? tool }}
          </span>
        </div>
      </div>
    </div>
  </div>
</template>
