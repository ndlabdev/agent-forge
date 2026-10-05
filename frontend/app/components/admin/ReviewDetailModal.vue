<script setup lang="ts">
import { useAdminReviewDetailQuery } from '~/queries/useAdmin'

const props = defineProps<{
  open: boolean
  reviewId: string | null
}>()

defineEmits<{
  close: []
}>()

const { data, isLoading } = useAdminReviewDetailQuery(
  computed(() => props.reviewId ?? '')
)
const review = computed(() => data.value?.data)

const infoItems = computed(() => {
  if (!review.value) return []
  return [
    { label: 'Agent', value: review.value.agent_name },
    { label: 'User', value: review.value.user_email },
    { label: 'Rating', value: `${review.value.rating}/5` },
    { label: 'Edited', value: review.value.is_edited ? 'Yes' : 'No' },
    { label: 'Created', value: formatDateTimeFull(review.value.created_at) },
    { label: 'Updated', value: review.value.updated_at ? formatDateTimeFull(review.value.updated_at) : '-' }
  ]
})
</script>

<template>
  <UModal
    :open="open"
    @close="$emit('close')"
  >
    <template #header>
      <div class="flex items-center gap-2">
        <h3 class="text-base font-semibold truncate">
          {{ review ? `Review for ${review.agent_name}` : 'Review Details' }}
        </h3>
        <UBadge
          v-if="review"
          :color="review.rating >= 4 ? 'success' : review.rating >= 3 ? 'warning' : 'error'"
          variant="subtle"
          size="xs"
        >
          <UIcon
            name="i-lucide-star"
            class="size-3 fill-current"
          />
          {{ review.rating }}/5
        </UBadge>
      </div>
    </template>

    <template #body>
      <div
        v-if="isLoading"
        class="space-y-3"
      >
        <USkeleton
          v-for="i in 6"
          :key="i"
          class="h-5 rounded"
        />
      </div>

      <div
        v-else-if="review"
        class="space-y-4"
      >
        <!-- Info grid -->
        <div class="grid grid-cols-2 gap-x-4 gap-y-2">
          <div
            v-for="item in infoItems"
            :key="item.label"
          >
            <p class="text-xs text-muted">
              {{ item.label }}
            </p>
            <p class="text-sm font-medium truncate">
              {{ item.value }}
            </p>
          </div>
        </div>

        <!-- Comment -->
        <div v-if="review.comment">
          <p class="text-xs text-muted mb-1">
            Comment
          </p>
          <div class="rounded-lg bg-muted/30 p-3 text-sm whitespace-pre-wrap break-words max-h-32 overflow-y-auto">
            {{ review.comment }}
          </div>
        </div>
      </div>
    </template>

    <template #footer>
      <div class="flex justify-end">
        <UButton
          color="neutral"
          variant="outline"
          @click="$emit('close')"
        >
          Close
        </UButton>
      </div>
    </template>
  </UModal>
</template>
