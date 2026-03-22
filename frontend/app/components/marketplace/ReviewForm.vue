<script setup lang="ts">
import type { ReviewOut } from '~/types/review'
import type { ReviewForm } from '~/validations/review'
import { reviewSchema } from '~/validations/review'
import {
  useCreateReviewMutation,
  useUpdateReviewMutation,
  useDeleteReviewMutation
} from '~/queries/useReviews'

const props = defineProps<{
  agentId: string
  existingReview?: ReviewOut | null
  isOwnAgent: boolean
}>()

const emit = defineEmits<{ saved: [] }>()

const toast = useToast()
const showDeleteConfirm = ref(false)
const isEditing = computed(() => !!props.existingReview)

const form = reactive<ReviewForm>({
  rating: props.existingReview?.rating ?? 0,
  comment: props.existingReview?.comment ?? ''
})

watch(() => props.existingReview, (review) => {
  if (review) {
    form.rating = review.rating
    form.comment = review.comment ?? ''
  } else {
    form.rating = 0
    form.comment = ''
  }
})

const { mutateAsync: createReview, isPending: isCreating } = useCreateReviewMutation(() => props.agentId)
const { mutateAsync: updateReview, isPending: isUpdating } = useUpdateReviewMutation(() => props.agentId)
const { mutateAsync: deleteReview, isPending: isDeleting } = useDeleteReviewMutation(() => props.agentId)

const isPending = computed(() => isCreating.value || isUpdating.value)

async function handleSubmit() {
  try {
    const body = {
      rating: form.rating,
      comment: form.comment.trim() || null
    }

    if (isEditing.value) {
      await updateReview(body)
      toast.add({ title: 'Review updated', color: 'success' })
    } else {
      await createReview(body)
      toast.add({ title: 'Review submitted', description: 'Thanks for your feedback!', color: 'success' })
    }
    emit('saved')
  } catch (err: unknown) {
    const msg = getErrorMessage(err, 'Failed to submit review.')
    toast.add({ title: 'Error', description: msg, color: 'error' })
  }
}

async function handleDelete() {
  try {
    await deleteReview()
    toast.add({ title: 'Review deleted', color: 'success' })
    form.rating = 0
    form.comment = ''
    showDeleteConfirm.value = false
    emit('saved')
  } catch (err: unknown) {
    const msg = getErrorMessage(err, 'Failed to delete review.')
    toast.add({ title: 'Error', description: msg, color: 'error' })
  }
}
</script>

<template>
  <div>
    <!-- Own agent notice -->
    <div
      v-if="isOwnAgent"
      class="flex items-center gap-3 p-3 rounded-xl bg-gray-50 dark:bg-gray-800/50 text-sm text-muted"
    >
      <UIcon
        name="i-lucide-info"
        class="w-4 h-4 shrink-0"
      />
      <span>You cannot review your own agent.</span>
    </div>

    <!-- Review form -->
    <UForm
      v-else
      :schema="reviewSchema"
      :state="form"
      class="space-y-4"
      @submit="handleSubmit"
    >
      <!-- Star rating picker -->
      <UFormField
        :label="isEditing ? 'Update your rating' : 'Your rating'"
        name="rating"
        required
      >
        <MarketplaceStarRating
          v-model="form.rating"
          size="lg"
        />
      </UFormField>

      <!-- Comment -->
      <UFormField
        label="Comment"
        name="comment"
        description="Optional — share your experience"
      >
        <UTextarea
          v-model="form.comment"
          :rows="3"
          placeholder="Share your experience with this agent..."
          :maxlength="2000"
          autoresize
          class="w-full"
        />
        <template
          v-if="form.comment.length > 0"
          #hint
        >
          {{ form.comment.length }}/2000
        </template>
      </UFormField>

      <!-- Actions -->
      <div class="flex items-center gap-2 pt-1">
        <UButton
          type="submit"
          :loading="isPending"
          size="sm"
        >
          {{ isEditing ? 'Update Review' : 'Submit Review' }}
        </UButton>

        <UButton
          v-if="isEditing"
          variant="soft"
          color="error"
          size="sm"
          :loading="isDeleting"
          @click="showDeleteConfirm = true"
        >
          Delete
        </UButton>
      </div>
    </UForm>

    <!-- Delete confirmation -->
    <CommonConfirmModal
      :open="showDeleteConfirm"
      title="Delete Review"
      description="Are you sure you want to delete your review? This action cannot be undone."
      confirm-label="Delete Review"
      confirm-color="error"
      :loading="isDeleting"
      @close="showDeleteConfirm = false"
      @confirm="handleDelete"
    />
  </div>
</template>
