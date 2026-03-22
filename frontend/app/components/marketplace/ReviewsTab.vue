<script setup lang="ts">
import { useMyReviewQuery } from '~/queries/useReviews'
import { useUserQuery } from '~/queries/useUser'

const props = defineProps<{
  agentId: string
  creatorId: string
}>()

const { data: myReviewData } = useMyReviewQuery(() => props.agentId)
const myReview = computed(() => myReviewData.value?.data ?? null)

const { data: userData } = useUserQuery()
const isOwnAgent = computed(() => userData.value?.data?.id === props.creatorId)

const showReviewModal = ref(false)
</script>

<template>
  <div class="space-y-5">
    <!-- Summary + Action bar -->
    <div class="flex flex-col sm:flex-row sm:items-center gap-4 rounded-2xl border border-gray-200 dark:border-gray-800 bg-white dark:bg-gray-900 p-4 sm:p-5">
      <div class="flex-1">
        <MarketplaceReviewSummary :agent-id="agentId" />
      </div>

      <USeparator
        orientation="vertical"
        class="hidden sm:block h-20"
      />
      <USeparator class="sm:hidden" />

      <div class="flex flex-col items-center gap-2 sm:w-40 shrink-0">
        <template v-if="isOwnAgent">
          <UIcon
            name="i-lucide-info"
            class="w-5 h-5 text-muted"
          />
          <p class="text-xs text-muted text-center">
            You cannot review your own agent
          </p>
        </template>
        <template v-else>
          <UButton
            :icon="myReview ? 'i-lucide-pencil' : 'i-lucide-message-square-plus'"
            size="sm"
            :variant="myReview ? 'soft' : 'solid'"
            block
            @click="showReviewModal = true"
          >
            {{ myReview ? 'Edit Review' : 'Write a Review' }}
          </UButton>
          <p
            v-if="myReview"
            class="text-[11px] text-muted text-center"
          >
            You rated {{ myReview.rating }}/5
          </p>
        </template>
      </div>
    </div>

    <!-- Review list -->
    <MarketplaceReviewList :agent-id="agentId" />

    <!-- Review form modal -->
    <MarketplaceReviewFormModal
      :open="showReviewModal"
      :agent-id="agentId"
      :existing-review="myReview"
      :is-own-agent="isOwnAgent"
      @close="showReviewModal = false"
    />
  </div>
</template>
