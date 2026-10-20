<script setup lang="ts">
import { useUpdateRatingMutation } from '~/queries/useRuns'
import type { RunFeedback, RunFeedbackReason } from '~/types/run'

interface Props {
  runId: string
  currentRating: number | null
  agentId?: string
  disabled?: boolean
}

const props = defineProps<Props>()
const emit = defineEmits<{ rated: [rating: number | null, feedback: RunFeedback | null] }>()

const toast = useToast()
const updateRating = useUpdateRatingMutation()

// After a thumbs-down: optionally say why (Auto-Optimize uses it).
const REASONS: { value: RunFeedbackReason, label: string }[] = [
  { value: 'wrong', label: 'Wrong or inaccurate' },
  { value: 'incomplete', label: 'Incomplete' },
  { value: 'ignored_instructions', label: 'Didn\'t follow instructions' },
  { value: 'format', label: 'Wrong format or tone' },
  { value: 'too_long', label: 'Too long' },
  { value: 'other', label: 'Other' }
]
const askWhy = ref(false)
const reason = ref<RunFeedbackReason | null>(null)
const comment = ref('')

async function save(rating: number | null, feedback: RunFeedback | null = null) {
  try {
    await updateRating.mutateAsync({ runId: props.runId, rating, feedback })
    emit('rated', rating, feedback)
    return true
  } catch (err: unknown) {
    const msg = getErrorMessage(err, 'Failed to update rating.')
    toast.add({ title: 'Error', description: msg, color: 'error' })
    return false
  }
}

async function onRate(value: number) {
  const newRating = props.currentRating === value ? null : value
  const ok = await save(newRating)
  await nextTick()
  askWhy.value = ok && newRating === RATING_NEGATIVE
  reason.value = null
  comment.value = ''
}

async function onSendReason() {
  if (!reason.value) return
  const ok = await save(RATING_NEGATIVE, { reason: reason.value, comment: comment.value.trim() || null })
  if (ok) {
    askWhy.value = false
    toast.add({ title: 'Thanks — noted', color: 'success' })
  }
}

const isLoading = computed(() => updateRating.isPending.value)
</script>

<template>
  <div class="flex items-center gap-1">
    <UTooltip
      arrow
      :text="currentRating === RATING_POSITIVE ? 'Remove positive rating' : 'Good response'"
    >
      <UButton
        icon="i-lucide-thumbs-up"
        :color="currentRating === RATING_POSITIVE ? 'success' : 'neutral'"
        :variant="currentRating === RATING_POSITIVE ? 'solid' : 'ghost'"
        size="xs"
        :loading="isLoading"
        :disabled="disabled"
        :aria-label="currentRating === RATING_POSITIVE ? 'Remove positive rating' : 'Good response'"
        @click="onRate(RATING_POSITIVE)"
      />
    </UTooltip>
    <UPopover
      v-model:open="askWhy"
      :content="{ side: 'bottom', align: 'end' }"
    >
      <UButton
        icon="i-lucide-thumbs-down"
        :color="currentRating === RATING_NEGATIVE ? 'error' : 'neutral'"
        :variant="currentRating === RATING_NEGATIVE ? 'solid' : 'ghost'"
        size="xs"
        :loading="isLoading"
        :disabled="disabled"
        :aria-label="currentRating === RATING_NEGATIVE ? 'Remove negative rating' : 'Bad response'"
        @click="onRate(RATING_NEGATIVE)"
      />
      <template #content>
        <div class="w-72 p-3 space-y-2">
          <p class="text-xs font-medium">
            What was wrong? <span class="text-muted font-normal">(optional)</span>
          </p>
          <div class="flex flex-wrap gap-1">
            <UButton
              v-for="r in REASONS"
              :key="r.value"
              size="xs"
              :variant="reason === r.value ? 'solid' : 'outline'"
              :color="reason === r.value ? 'primary' : 'neutral'"
              @click="reason = r.value"
            >
              {{ r.label }}
            </UButton>
          </div>
          <UTextarea
            v-model="comment"
            :rows="2"
            :maxlength="500"
            placeholder="What should it have done? (optional)"
            class="w-full text-xs"
          />
          <div class="flex justify-end gap-1">
            <UButton
              size="xs"
              variant="ghost"
              color="neutral"
              @click="askWhy = false"
            >
              Skip
            </UButton>
            <UButton
              size="xs"
              :disabled="!reason"
              :loading="isLoading"
              @click="onSendReason"
            >
              Send
            </UButton>
          </div>
        </div>
      </template>
    </UPopover>
  </div>
</template>
