<script setup lang="ts">
import type { FineTuneJobOut } from '~/types/fine-tune'

interface Props {
  jobs: FineTuneJobOut[]
  loading: boolean
  hasReadyDatasets: boolean
  cancelPending: boolean
  applyPending: boolean
}

defineProps<Props>()

const emit = defineEmits<{
  startJob: []
  cancelJob: [jobId: string]
  applyModel: [jobId: string]
}>()

function isActiveJob(job: FineTuneJobOut): boolean {
  return FINE_TUNE_ACTIVE_STATUSES.has(job.status)
}

function formatDate(date: string): string {
  return new Date(date).toLocaleDateString()
}
</script>

<template>
  <div>
    <div class="flex items-center justify-between mb-4">
      <h3 class="text-sm font-semibold">
        Fine-tune Jobs
      </h3>
      <UButton
        icon="i-lucide-plus"
        size="xs"
        :disabled="!hasReadyDatasets"
        @click="emit('startJob')"
      >
        New Job
      </UButton>
    </div>

    <div v-if="loading">
      <USkeleton class="h-20 rounded-lg" />
    </div>

    <UEmpty
      v-else-if="jobs.length === 0"
      icon="i-lucide-sparkles"
      title="No fine-tune jobs yet"
      :description="`Create a dataset with at least ${FINE_TUNE_MIN_DATASET_RUNS} positively-rated runs, then start a job.`"
    />

    <div
      v-else
      class="space-y-3"
    >
      <div
        v-for="job in jobs"
        :key="job.id"
        class="rounded-lg border border-default p-4"
      >
        <div class="flex items-center justify-between">
          <div class="flex items-center gap-2">
            <UBadge
              :color="FINE_TUNE_JOB_STATUS_COLORS[job.status] ?? 'neutral'"
              variant="subtle"
              size="xs"
            >
              {{ job.status }}
            </UBadge>
            <span class="text-sm font-medium">{{ job.base_model }}</span>
            <span class="text-xs text-muted">{{ job.run_count }} runs, {{ job.epochs }} epochs</span>
          </div>
          <div class="flex items-center gap-1">
            <UButton
              v-if="isActiveJob(job)"
              icon="i-lucide-x"
              color="error"
              variant="ghost"
              size="xs"
              :loading="cancelPending"
              @click="emit('cancelJob', job.id)"
            />
            <UButton
              v-if="job.status === FINE_TUNE_STATUS_SUCCEEDED && job.openai_model_id"
              icon="i-lucide-check"
              size="xs"
              :loading="applyPending"
              @click="emit('applyModel', job.id)"
            >
              Apply Model
            </UButton>
          </div>
        </div>
        <div
          v-if="job.openai_model_id"
          class="mt-2 text-xs text-muted"
        >
          Model: <code class="text-primary">{{ job.openai_model_id }}</code>
        </div>
        <div
          v-if="job.trained_tokens"
          class="text-xs text-muted"
        >
          Trained tokens: {{ job.trained_tokens.toLocaleString() }}
        </div>
        <div
          v-if="job.error_message"
          class="mt-2 text-xs text-error"
        >
          {{ job.error_message }}
        </div>
        <div class="mt-1 text-xs text-muted">
          Created {{ formatDate(job.created_at) }}
        </div>
      </div>
    </div>
  </div>
</template>
