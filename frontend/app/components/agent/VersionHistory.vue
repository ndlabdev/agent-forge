<script setup lang="ts">
import { useAgentVersionsQuery, useAgentVersionDiffQuery, useRestoreVersionMutation } from '~/queries/useAgentVersions'
import type { PipelineStepDef } from '~/types/pipeline'
import { toDisplay, whenWords } from '~/utils/pipelineRefs'

const props = defineProps<{ agentId: string, currentVersion: number, multiStep?: boolean }>()

const toast = useToast()

const { data, isLoading, hasNextPage, fetchNextPage, isFetchingNextPage } = useAgentVersionsQuery(() => props.agentId)
const restoreMutation = useRestoreVersionMutation(() => props.agentId)

const versions = computed(() => data.value?.pages.flatMap(p => p.data) ?? [])
const total = computed(() => data.value?.pages[0]?.meta?.total ?? 0)

// Diff expansion
const expandedVersion = ref<number | null>(null)
const { data: diffData, isLoading: diffLoading } = useAgentVersionDiffQuery(
  () => props.agentId,
  expandedVersion
)
const diffs = computed(() => diffData.value?.data ?? [])

function toggleDiff(version: number) {
  expandedVersion.value = expandedVersion.value === version ? null : version
}

// Restore confirm
const showConfirm = ref(false)
const restoreTarget = ref<number | null>(null)

function askRestore(version: number) {
  restoreTarget.value = version
  showConfirm.value = true
}

async function onConfirmRestore() {
  if (restoreTarget.value === null) return
  showConfirm.value = false

  try {
    await restoreMutation.mutateAsync(restoreTarget.value)
    expandedVersion.value = null
    toast.add({ title: `Restored to version ${restoreTarget.value}`, color: 'success' })
  } catch (err: unknown) {
    const msg = getErrorMessage(err, 'Failed to restore version.')
    toast.add({ title: 'Error', description: msg, color: 'error' })
  }
}

const FIELD_LABELS: Record<string, string> = { pipeline: 'Steps' }

// One line per step: what it is and what it asks for, with steps shown by number.
function describeSteps(steps: PipelineStepDef[]): string {
  const ordered = steps.map(step => ({ id: step.id ?? '' }))
  const clip = (text?: string) => {
    const shown = toDisplay(text ?? '', ordered)
    return shown.length > 240 ? `${shown.slice(0, 240)}…` : shown
  }
  return steps.map((step, index) => {
    const condition = whenWords(step, ordered)
    const tail = condition ? ` (${condition})` : ''
    const name = step.name ? `${step.name}: ` : ''
    if (step.step_type === 'parallel') return `${index + 1}. ${name}${step.branches?.length ?? 0} agents at the same time${tail}`
    if (step.step_type === 'approval') return `${index + 1}. ${name}Approval${step.approval?.message_template ? `: ${clip(step.approval.message_template)}` : ''}${tail}`
    return `${index + 1}. ${name}${clip(step.task_template)}${tail}`
  }).join('\n')
}

function formatDiffValue(val: unknown, field?: string): string {
  if (val === null || val === undefined) return '(empty)'
  if (field === 'pipeline' && Array.isArray(val)) return describeSteps(val as PipelineStepDef[])
  if (Array.isArray(val)) return val.join(', ') || '(none)'
  if (typeof val === 'boolean') return val ? 'Yes' : 'No'
  const s = String(val)
  return s.length > 120 ? s.slice(0, 120) + '...' : s
}
</script>

<template>
  <div>
    <div class="flex items-center justify-between mb-4">
      <p class="text-sm text-muted">
        Current version: <strong>{{ currentVersion }}</strong>
        <span v-if="total > 0"> &middot; {{ total }} snapshot{{ total === 1 ? '' : 's' }}</span>
      </p>
    </div>

    <!-- Loading -->
    <div
      v-if="isLoading"
      class="space-y-3"
    >
      <USkeleton
        v-for="i in 3"
        :key="i"
        class="h-16 rounded-xl"
      />
    </div>

    <!-- Empty state -->
    <div
      v-else-if="versions.length === 0"
      class="rounded-xl border border-gray-200 dark:border-gray-800 bg-gray-50 dark:bg-gray-800/50 py-10 flex flex-col items-center justify-center gap-3"
    >
      <div class="flex items-center justify-center w-12 h-12 rounded-xl bg-gray-100 dark:bg-gray-800">
        <UIcon
          name="i-lucide-history"
          class="w-6 h-6 text-muted"
        />
      </div>
      <p class="text-sm text-muted">
        No earlier versions yet. One is kept each time you change the agent.
      </p>
    </div>

    <!-- Version list -->
    <div
      v-else
      class="space-y-3"
    >
      <div
        v-for="v in versions"
        :key="v.version"
        class="rounded-xl border border-gray-200 dark:border-gray-800 bg-white dark:bg-gray-900 transition-shadow hover:shadow-sm"
      >
        <!-- Version header -->
        <div class="flex items-center justify-between gap-3 p-4">
          <div class="flex items-center gap-3 min-w-0">
            <span class="inline-flex items-center justify-center w-8 h-8 rounded-lg bg-primary/10 text-primary text-sm font-semibold shrink-0">
              v{{ v.version }}
            </span>
            <div class="min-w-0">
              <p class="text-sm font-medium truncate">
                {{ v.name }}
              </p>
              <div class="flex items-center gap-2 text-xs text-muted mt-0.5">
                <template v-if="!multiStep">
                  <span>{{ v.model_preference }}</span>
                  <span>&middot;</span>
                </template>
                <span>{{ formatTimeAgo(v.created_at) }}</span>
              </div>
            </div>
          </div>
          <div class="flex items-center gap-1 shrink-0">
            <UButton
              icon="i-lucide-diff"
              size="xs"
              color="neutral"
              variant="ghost"
              :loading="expandedVersion === v.version && diffLoading"
              @click="toggleDiff(v.version)"
            >
              {{ expandedVersion === v.version ? 'Hide' : 'Diff' }}
            </UButton>
            <UButton
              icon="i-lucide-undo-2"
              size="xs"
              color="primary"
              variant="soft"
              :loading="restoreMutation.isPending.value"
              @click="askRestore(v.version)"
            >
              Restore
            </UButton>
          </div>
        </div>

        <!-- Diff panel -->
        <div
          v-if="expandedVersion === v.version && !diffLoading"
          class="border-t border-gray-200 dark:border-gray-800 px-4 py-3"
        >
          <div
            v-if="diffs.length === 0"
            class="text-sm text-muted text-center py-2"
          >
            No differences from current version.
          </div>
          <div
            v-else
            class="space-y-2"
          >
            <div
              v-for="d in diffs"
              :key="d.field"
              class="text-sm"
            >
              <p class="font-medium text-xs uppercase tracking-wide text-muted mb-1">
                {{ FIELD_LABELS[d.field] ?? d.field.replace('_', ' ') }}
              </p>
              <div class="grid grid-cols-2 gap-2 text-xs">
                <div class="rounded-lg bg-red-50 dark:bg-red-950/20 p-2 break-all whitespace-pre-line">
                  <span class="text-red-600 dark:text-red-400">{{ formatDiffValue(d.old, d.field) }}</span>
                </div>
                <div class="rounded-lg bg-green-50 dark:bg-green-950/20 p-2 break-all whitespace-pre-line">
                  <span class="text-green-600 dark:text-green-400">{{ formatDiffValue(d.new, d.field) }}</span>
                </div>
              </div>
            </div>
          </div>
        </div>
      </div>

      <!-- Load more -->
      <div
        v-if="hasNextPage"
        class="flex justify-center pt-2"
      >
        <UButton
          size="sm"
          color="neutral"
          variant="outline"
          :loading="isFetchingNextPage"
          @click="() => { fetchNextPage() }"
        >
          Load more
        </UButton>
      </div>
    </div>

    <!-- Restore confirm dialog -->
    <CommonConfirmModal
      :open="showConfirm"
      title="Restore version?"
      :description="`The agent goes back to how it was at version ${restoreTarget}. How it is now is kept as a version too, so you can come back to it. Whether the agent is public stays as it is now.`"
      confirm-label="Restore"
      @close="showConfirm = false"
      @confirm="onConfirmRestore"
      @after:leave="restoreTarget = null"
    />
  </div>
</template>
