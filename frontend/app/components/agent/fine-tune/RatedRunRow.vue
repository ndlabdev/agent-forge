<script setup lang="ts">
import type { RatedRunItem } from '~/types/fine-tune'

interface Props {
  run: RatedRunItem
  selected: boolean
  disabled: boolean
  inDataset?: boolean
}

defineProps<Props>()

const emit = defineEmits<{
  toggle: [value: boolean | 'indeterminate']
}>()

function formatDate(date: string | null): string {
  if (!date) return ''
  return new Date(date).toLocaleDateString(undefined, { month: 'short', day: 'numeric' })
}
</script>

<template>
  <label
    class="flex items-center gap-3 px-3 py-2.5 transition-colors"
    :class="[
      inDataset ? 'bg-elevated/50 cursor-default' : 'hover:bg-elevated cursor-pointer',
      disabled && !inDataset ? 'opacity-60' : ''
    ]"
  >
    <UCheckbox
      :model-value="selected"
      :disabled="disabled || inDataset"
      @update:model-value="emit('toggle', $event)"
    />
    <div class="flex-1 min-w-0">
      <p class="text-sm truncate">
        {{ run.task }}
      </p>
      <div class="flex items-center gap-2 mt-0.5">
        <UBadge
          v-if="inDataset"
          color="success"
          variant="subtle"
          size="xs"
        >
          Already in dataset
        </UBadge>
        <UBadge
          v-if="run.model_used"
          color="neutral"
          variant="subtle"
          size="xs"
        >
          {{ run.model_used }}
        </UBadge>
        <span
          v-if="run.created_at"
          class="text-xs text-muted"
        >
          {{ formatDate(run.created_at) }}
        </span>
      </div>
    </div>
    <UIcon
      name="i-lucide-thumbs-up"
      class="w-3.5 h-3.5 text-success shrink-0"
    />
  </label>
</template>
