<script setup lang="ts">
import { useAdminRunDetailQuery } from '~/queries/useAdmin'
import { STATUS_LABELS } from '~/utils/constants'
import type { BadgeColor } from '~/types/ui'

const { modelLabels } = useAIModelMaps()

const props = defineProps<{
  open: boolean
  runId: string | null
}>()

defineEmits<{
  close: []
}>()

const { data, isLoading } = useAdminRunDetailQuery(
  computed(() => props.runId ?? '')
)
const run = computed(() => data.value?.data)

const toast = useToast()
const copiedResult = ref(false)

async function onCopyResult() {
  if (!run.value?.result) return
  try {
    await navigator.clipboard.writeText(run.value.result)
    copiedResult.value = true
    toast.add({ title: 'Result copied', color: 'success' })
    setTimeout(() => {
      copiedResult.value = false
    }, 2000)
  } catch {
    toast.add({ title: 'Failed to copy', color: 'error' })
  }
}

const STATUS_BADGE_COLORS: Record<string, BadgeColor> = {
  success: 'success',
  error: 'error',
  timeout: 'warning',
  running: 'info',
  pending: 'neutral'
}

// A run is part of an agent-to-agent delegation tree when it's a child (has a
// parent/root or depth > 0). Root coordinators can't be detected here cheaply.
const isDelegationChild = computed(
  () => !!run.value && (run.value.depth > 0 || !!run.value.parent_run_id || !!run.value.root_run_id)
)
const attachments = computed(() => run.value?.attachments ?? [])

const infoItems = computed(() => {
  if (!run.value) return []
  return [
    { label: 'Agent', value: run.value.agent_name || run.value.agent_id },
    { label: 'Owner', value: run.value.owner_email },
    { label: 'Model', value: run.value.model_used ? (modelLabels.value[run.value.model_used] || run.value.model_used) : '—' },
    { label: 'Credits', value: `${run.value.credits_used} credits` },
    { label: 'Tokens', value: formatNumber(run.value.total_tokens) },
    { label: 'Cost', value: formatCost(run.value.total_cost) },
    { label: 'Duration', value: formatDuration(run.value.duration_ms) },
    { label: 'Created', value: formatDateTimeFull(run.value.created_at) },
    { label: 'Started', value: run.value.started_at ? formatDateTimeFull(run.value.started_at) : '—' },
    { label: 'Completed', value: run.value.completed_at ? formatDateTimeFull(run.value.completed_at) : '—' }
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
          Run Details
        </h3>
        <UBadge
          v-if="run"
          :color="STATUS_BADGE_COLORS[run.status] || 'neutral'"
          variant="subtle"
          size="xs"
        >
          {{ STATUS_LABELS[run.status] || run.status }}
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
        v-else-if="run"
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

        <!-- Delegation (agent-to-agent) -->
        <div
          v-if="isDelegationChild"
          class="rounded-lg border border-violet-200 dark:border-violet-800 bg-violet-50/50 dark:bg-violet-950/20 p-3 text-sm"
        >
          <div class="flex items-center gap-2 mb-1">
            <UIcon
              name="i-lucide-network"
              class="size-4 text-violet-500"
            />
            <span class="font-medium">Delegation child (depth {{ run.depth }})</span>
          </div>
          <p class="text-xs text-muted">
            Parent: <span class="font-mono">{{ run.parent_run_id || '—' }}</span>
          </p>
          <NuxtLink
            v-if="run.root_run_id"
            :to="`/runs/${run.root_run_id}`"
            class="text-xs text-primary hover:underline font-mono"
          >
            View delegation tree (root {{ run.root_run_id.slice(0, 8) }}…)
          </NuxtLink>
        </div>

        <!-- Attachments (multi-modal) -->
        <div v-if="attachments.length">
          <p class="text-xs text-muted mb-1">
            Attachments ({{ attachments.length }})
          </p>
          <ul class="rounded-lg bg-muted/30 p-3 text-sm space-y-1">
            <li
              v-for="(att, i) in attachments"
              :key="i"
              class="flex items-center gap-2"
            >
              <UIcon
                :name="att.content_type?.startsWith('image/')
                  ? 'i-lucide-image'
                  : att.content_type?.startsWith('audio/') ? 'i-lucide-file-audio' : 'i-lucide-file'"
                class="size-4 text-muted shrink-0"
              />
              <span class="truncate flex-1">{{ att.filename || 'file' }}</span>
              <span class="text-xs text-muted shrink-0">{{ att.content_type || '' }}</span>
            </li>
          </ul>
        </div>

        <!-- Task -->
        <div>
          <p class="text-xs text-muted mb-1">
            Task
          </p>
          <div class="rounded-lg bg-muted/30 p-3 text-sm whitespace-pre-wrap break-words max-h-40 overflow-y-auto">
            {{ run.task || 'No task' }}
          </div>
        </div>

        <!-- Result -->
        <div v-if="run.result">
          <div class="flex items-center justify-between mb-1">
            <p class="text-xs text-muted">
              Result
            </p>
            <UTooltip text="Copy result">
              <UButton
                :icon="copiedResult ? 'i-lucide-check' : 'i-lucide-copy'"
                size="xs"
                variant="ghost"
                :color="copiedResult ? 'success' : 'neutral'"
                @click="onCopyResult"
              />
            </UTooltip>
          </div>
          <div class="rounded-lg bg-muted/30 p-3 text-sm max-h-48 overflow-y-auto prose prose-sm dark:prose-invert max-w-none prose-headings:mt-3 prose-headings:mb-1 prose-p:my-1.5 prose-pre:my-2 prose-ul:my-1.5 prose-ol:my-1.5 prose-li:my-0 prose-code:text-xs prose-code:before:content-none prose-code:after:content-none">
            <MDC :value="citationsToMdc(run.result)" />
          </div>
        </div>

        <!-- Error -->
        <div v-if="run.error_message">
          <p class="text-xs text-muted mb-1">
            Error
          </p>
          <div class="rounded-lg bg-red-50 dark:bg-red-900/20 p-3 text-sm text-red-700 dark:text-red-300 whitespace-pre-wrap break-words max-h-40 overflow-y-auto">
            {{ run.error_message }}
          </div>
        </div>

        <!-- Steps -->
        <div v-if="run.steps && run.steps.length > 0">
          <p class="text-xs text-muted mb-1">
            Steps ({{ run.steps.length }})
          </p>
          <div class="rounded-lg bg-muted/30 p-3 text-xs whitespace-pre-wrap break-words max-h-60 overflow-y-auto">
            {{ JSON.stringify(run.steps, null, 2) }}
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
