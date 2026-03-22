<script setup lang="ts">
import { useReviewSummaryQuery } from '~/queries/useReviews'

const props = defineProps<{
  agentId: string
}>()

const { data: summaryData, isLoading } = useReviewSummaryQuery(() => props.agentId)
const summary = computed(() => summaryData.value?.data)

const maxCount = computed(() => {
  if (!summary.value) return 1
  return Math.max(...Object.values(summary.value.distribution), 1)
})

const totalReviews = computed(() => summary.value?.review_count ?? 0)
</script>

<template>
  <div
    v-if="isLoading"
    class="space-y-3"
  >
    <div class="flex items-center gap-3">
      <USkeleton class="h-12 w-16 rounded-lg" />
      <div class="space-y-1.5">
        <USkeleton class="h-4 w-24 rounded" />
        <USkeleton class="h-3 w-16 rounded" />
      </div>
    </div>
    <div
      v-for="i in 5"
      :key="i"
      class="flex items-center gap-2"
    >
      <USkeleton class="h-2.5 w-full rounded-full" />
    </div>
  </div>

  <div
    v-else-if="summary"
    class="space-y-4"
  >
    <!-- Headline rating -->
    <div class="flex items-center gap-3 sm:gap-4">
      <div class="flex flex-col items-center justify-center w-14 h-14 sm:w-18 sm:h-18 rounded-xl sm:rounded-2xl bg-yellow-50 dark:bg-yellow-950/30">
        <span class="text-2xl sm:text-3xl font-bold text-yellow-500 dark:text-yellow-400">
          {{ summary.avg_rating.toFixed(1) }}
        </span>
      </div>
      <div>
        <MarketplaceStarRating
          :model-value="summary.avg_rating"
          readonly
          size="sm"
        />
        <p class="text-xs sm:text-sm text-muted mt-1">
          {{ totalReviews }} {{ totalReviews === 1 ? 'review' : 'reviews' }}
        </p>
      </div>
    </div>

    <!-- Distribution bars -->
    <div class="space-y-1.5 sm:space-y-2">
      <div
        v-for="star in [5, 4, 3, 2, 1]"
        :key="star"
        class="flex items-center gap-2 sm:gap-2.5 text-xs group"
      >
        <div class="flex items-center gap-1 w-8 justify-end">
          <span class="text-muted font-medium">{{ star }}</span>
          <UIcon
            name="i-lucide-star"
            class="w-3 h-3 text-yellow-400"
          />
        </div>
        <div class="flex-1 h-2.5 bg-gray-100 dark:bg-gray-800 rounded-full overflow-hidden">
          <div
            class="h-full rounded-full transition-all duration-500 ease-out"
            :class="star >= 4 ? 'bg-yellow-400' : star === 3 ? 'bg-yellow-300' : 'bg-gray-300 dark:bg-gray-600'"
            :style="{ width: `${((summary.distribution[String(star)] ?? 0) / maxCount) * 100}%` }"
          />
        </div>
        <span class="w-7 text-right text-muted font-medium tabular-nums">
          {{ summary.distribution[String(star)] }}
        </span>
      </div>
    </div>
  </div>

  <!-- No reviews -->
  <div
    v-else
    class="text-center py-4"
  >
    <UIcon
      name="i-lucide-star"
      class="w-6 h-6 text-muted mx-auto mb-2"
    />
    <p class="text-xs text-muted">
      No ratings yet
    </p>
  </div>
</template>
