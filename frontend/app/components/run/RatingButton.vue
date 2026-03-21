<script setup lang="ts">
import { useUpdateRatingMutation } from '~/queries/useRuns'

interface Props {
  runId: string
  currentRating: number | null
  agentId?: string
  disabled?: boolean
}

const props = defineProps<Props>()

const toast = useToast()
const agentIdRef = computed(() => props.agentId)
const updateRating = useUpdateRatingMutation(agentIdRef)

async function onRate(value: number) {
  const newRating = props.currentRating === value ? null : value
  try {
    await updateRating.mutateAsync({ runId: props.runId, rating: newRating })
  } catch (err: unknown) {
    const msg = getErrorMessage(err, 'Failed to update rating.')
    toast.add({ title: 'Error', description: msg, color: 'error' })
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
        @click="onRate(RATING_POSITIVE)"
      />
    </UTooltip>
    <UTooltip
      arrow
      :text="currentRating === RATING_NEGATIVE ? 'Remove negative rating' : 'Bad response'"
    >
      <UButton
        icon="i-lucide-thumbs-down"
        :color="currentRating === RATING_NEGATIVE ? 'error' : 'neutral'"
        :variant="currentRating === RATING_NEGATIVE ? 'solid' : 'ghost'"
        size="xs"
        :loading="isLoading"
        :disabled="disabled"
        @click="onRate(RATING_NEGATIVE)"
      />
    </UTooltip>
  </div>
</template>
