<script setup lang="ts">
import type { ReviewOut } from '~/types/review'

const props = defineProps<{
  open: boolean
  agentId: string
  existingReview?: ReviewOut | null
  isOwnAgent: boolean
}>()

const emit = defineEmits<{
  'close': []
}>()

function handleSaved() {
  emit('close')
}
</script>

<template>
  <UModal
    :open="open"
    @close="$emit('close')"
  >
    <template #header>
      <div class="flex items-center gap-2">
        <UIcon
          :name="existingReview ? 'i-lucide-pencil' : 'i-lucide-message-square-plus'"
          class="w-5 h-5 text-primary"
        />
        <h3 class="text-base font-semibold">
          {{ existingReview ? 'Edit Your Review' : 'Write a Review' }}
        </h3>
      </div>
    </template>
    <template #body>
      <MarketplaceReviewForm
        :agent-id="agentId"
        :existing-review="existingReview"
        :is-own-agent="isOwnAgent"
        @saved="handleSaved"
      />
    </template>
  </UModal>
</template>
