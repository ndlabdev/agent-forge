<script setup lang="ts">
import { useReviewsQuery } from '~/queries/useReviews'

const props = defineProps<{
  agentId: string
}>()

const {
  data: reviewsData,
  isLoading,
  hasNextPage,
  isFetchingNextPage,
  fetchNextPage
} = useReviewsQuery(() => props.agentId)

const reviews = computed(() => reviewsData.value?.pages.flatMap(p => p.data) ?? [])
const totalReviews = computed(() => reviewsData.value?.pages[0]?.meta?.total ?? 0)
const loadedCount = computed(() => reviews.value.length)
</script>

<template>
  <div class="space-y-4">
    <!-- Header with count -->
    <div
      v-if="!isLoading && totalReviews > 0"
      class="flex items-center justify-between"
    >
      <h3 class="text-sm font-semibold flex items-center gap-2">
        <UIcon
          name="i-lucide-message-square"
          class="w-4 h-4 text-muted"
        />
        Reviews
        <UBadge
          size="xs"
          variant="subtle"
          color="neutral"
        >
          {{ totalReviews }}
        </UBadge>
      </h3>
      <span class="text-[11px] text-muted">
        Showing {{ loadedCount }} of {{ totalReviews }}
      </span>
    </div>

    <!-- Loading -->
    <div
      v-if="isLoading"
      class="space-y-4"
    >
      <div
        v-for="i in 3"
        :key="i"
        class="rounded-2xl border border-gray-200 dark:border-gray-800 p-5 space-y-3"
      >
        <div class="flex items-center gap-3">
          <USkeleton class="w-9 h-9 rounded-full" />
          <div class="space-y-1.5">
            <USkeleton class="h-4 w-28 rounded" />
            <USkeleton class="h-3 w-20 rounded" />
          </div>
        </div>
        <USkeleton class="h-4 w-full rounded" />
        <USkeleton class="h-4 w-3/4 rounded" />
      </div>
    </div>

    <!-- Empty -->
    <div
      v-else-if="reviews.length === 0"
      class="flex flex-col items-center justify-center py-12 rounded-2xl border border-dashed border-gray-200 dark:border-gray-800"
    >
      <div class="flex items-center justify-center w-12 h-12 rounded-xl bg-gray-100 dark:bg-gray-800 mb-3">
        <UIcon
          name="i-lucide-message-square"
          class="w-6 h-6 text-muted"
        />
      </div>
      <p class="text-sm font-medium mb-0.5">
        No reviews yet
      </p>
      <p class="text-xs text-muted">
        Be the first to share your experience!
      </p>
    </div>

    <!-- Reviews -->
    <template v-else>
      <div class="max-h-150 overflow-y-auto space-y-4 pr-1">
        <div
          v-for="review in reviews"
          :key="review.id"
          class="rounded-2xl border border-gray-200 dark:border-gray-800 bg-white dark:bg-gray-900 p-4 sm:p-5 space-y-3 transition-colors hover:border-gray-300 dark:hover:border-gray-700"
        >
          <div class="flex items-start justify-between gap-3">
            <div class="flex items-center gap-3">
              <!-- Avatar placeholder -->
              <div class="flex items-center justify-center w-9 h-9 rounded-full bg-linear-to-br from-primary-100 to-primary-200 dark:from-primary-900 dark:to-primary-800 shrink-0">
                <span class="text-xs font-semibold text-primary-600 dark:text-primary-400">
                  {{ (review.reviewer_name || 'A').charAt(0).toUpperCase() }}
                </span>
              </div>
              <div>
                <div class="flex items-center gap-2">
                  <span class="text-sm font-semibold">{{ review.reviewer_name }}</span>
                  <UBadge
                    v-if="review.is_edited"
                    size="xs"
                    variant="subtle"
                    color="neutral"
                  >
                    edited
                  </UBadge>
                </div>
                <div class="flex items-center gap-2 mt-0.5">
                  <MarketplaceStarRating
                    :model-value="review.rating"
                    readonly
                    size="xs"
                  />
                  <UTooltip
                    arrow
                    :text="formatDateTime(review.created_at)"
                  >
                    <span class="text-[11px] text-muted">
                      {{ formatTimeAgo(review.created_at) }}
                    </span>
                  </UTooltip>
                </div>
              </div>
            </div>
          </div>

          <p
            v-if="review.comment"
            class="text-sm text-muted leading-relaxed pl-0 sm:pl-12"
          >
            {{ review.comment }}
          </p>
        </div>
      </div>

      <!-- Pagination footer -->
      <div
        v-if="hasNextPage || loadedCount > 0"
        class="flex items-center justify-between pt-2"
      >
        <span class="text-xs text-muted">
          {{ loadedCount }} of {{ totalReviews }} reviews
        </span>
        <UButton
          v-if="hasNextPage"
          variant="soft"
          color="neutral"
          size="sm"
          :loading="isFetchingNextPage"
          icon="i-lucide-chevrons-down"
          @click="fetchNextPage()"
        >
          Load more
        </UButton>
      </div>
    </template>
  </div>
</template>
