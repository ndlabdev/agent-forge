<script setup lang="ts">
import type { DatasetRunOut } from '~/types/fine-tune'

interface Props {
  runs: DatasetRunOut[]
  loading: boolean
  datasetId: string
  removePending: boolean
}

defineProps<Props>()

const emit = defineEmits<{
  removeRun: [datasetId: string, runId: string]
}>()
</script>

<template>
  <div class="border-t border-default">
    <div
      v-if="loading"
      class="p-4"
    >
      <USkeleton class="h-10 rounded" />
    </div>

    <div
      v-else-if="runs.length === 0"
      class="p-4 text-center text-xs text-muted"
    >
      No runs in this dataset
    </div>

    <div
      v-else
      class="divide-y divide-default max-h-60 overflow-y-auto"
    >
      <div
        v-for="dr in runs"
        :key="dr.id"
        class="flex items-center gap-3 px-4 py-2.5 group"
      >
        <div class="flex-1 min-w-0">
          <p class="text-sm truncate">
            {{ dr.task ?? dr.run_id }}
          </p>
          <span
            v-if="dr.model_used"
            class="text-xs text-muted"
          >
            {{ dr.model_used }}
          </span>
        </div>
        <UTooltip
          arrow
          text="Remove from dataset"
        >
          <UButton
            icon="i-lucide-x"
            color="error"
            variant="ghost"
            size="xs"
            class="opacity-0 group-hover:opacity-100 transition-opacity"
            :loading="removePending"
            @click="emit('removeRun', datasetId, dr.run_id)"
          />
        </UTooltip>
      </div>
    </div>
  </div>
</template>
