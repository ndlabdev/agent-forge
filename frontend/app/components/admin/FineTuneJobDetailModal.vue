<script setup lang="ts">
import { useAdminFineTuneJobDetailQuery } from '~/queries/useAdmin'

const props = defineProps<{
  open: boolean
  jobId: string | null
}>()

defineEmits<{
  close: []
}>()

const { data, isLoading } = useAdminFineTuneJobDetailQuery(
  computed(() => props.jobId ?? '')
)
const job = computed(() => data.value?.data)

const infoItems = computed(() => {
  if (!job.value) return []
  return [
    { label: 'Agent', value: job.value.agent_name },
    { label: 'Owner', value: job.value.owner_email },
    { label: 'Base Model', value: job.value.base_model },
    { label: 'Dataset', value: job.value.dataset_name || '-' },
    { label: 'Epochs', value: String(job.value.epochs) },
    { label: 'Trained Tokens', value: job.value.trained_tokens != null ? formatNumber(job.value.trained_tokens) : '-' },
    { label: 'Run Count', value: String(job.value.run_count) },
    { label: 'OpenAI Job ID', value: job.value.openai_job_id || '-' },
    { label: 'OpenAI Model', value: job.value.openai_model_id || '-' },
    { label: 'Started', value: job.value.started_at ? formatDateTimeFull(job.value.started_at) : '-' },
    { label: 'Completed', value: job.value.completed_at ? formatDateTimeFull(job.value.completed_at) : '-' },
    { label: 'Created', value: formatDateTimeFull(job.value.created_at) }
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
        <h3 class="text-base font-semibold">
          Fine-tune Job
        </h3>
        <UBadge
          v-if="job"
          :color="FINE_TUNE_JOB_STATUS_COLORS[job.status] || 'neutral'"
          variant="subtle"
          size="xs"
        >
          {{ job.status }}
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
        v-else-if="job"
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
              <template v-if="item.label === 'Status'">
                <UBadge
                  :color="FINE_TUNE_JOB_STATUS_COLORS[job.status] || 'neutral'"
                  variant="subtle"
                  size="xs"
                >
                  {{ job.status }}
                </UBadge>
              </template>
              <template v-else>
                {{ item.value }}
              </template>
            </p>
          </div>
        </div>

        <!-- Error Message -->
        <div v-if="job.error_message">
          <p class="text-xs text-muted mb-1">
            Error Message
          </p>
          <div class="rounded bg-error-50 p-3 text-sm whitespace-pre-wrap break-words max-h-40 overflow-y-auto">
            {{ job.error_message }}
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
