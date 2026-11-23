<script setup lang="ts">
import type { GuardrailsConfig } from '~/types/guardrails'
import { guardrailsSentence } from '~/utils/guardrails'
import { useAgentVersionsQuery, useAgentVersionDiffQuery, useRestoreVersionMutation } from '~/queries/useAgentVersions'
import type { PipelineStepDef } from '~/types/pipeline'
import { toDisplay, whenWords } from '~/utils/pipelineRefs'
import { lineDiff, type DiffLine } from '~/utils/lineDiff'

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
    const restored = await restoreMutation.mutateAsync(restoreTarget.value)
    expandedVersion.value = null
    const leftOut = restored.left_out ?? []
    toast.add(leftOut.length
      ? { title: `Restored to version ${restoreTarget.value}, except:`, description: leftOut.join(' '), color: 'warning', duration: 12000 }
      : { title: `Restored to version ${restoreTarget.value}`, color: 'success' })
  } catch (err: unknown) {
    const msg = getErrorMessage(err, 'Failed to restore version.')
    toast.add({ title: 'Error', description: msg, color: 'error' })
  }
}

const FIELD_LABELS: Record<string, string> = {
  name: 'Name',
  description: 'Description',
  system_prompt: 'Prompt',
  model_preference: 'Model',
  tools: 'Tools',
  max_steps: 'Max steps',
  max_budget: 'Budget per run',
  is_public: 'Public',
  pipeline: 'Steps',
  output_schema: 'Answer format',
  collaboration_config: 'Collaboration',
  prompt_template_id: 'Prompt Library template',
  prompt_version_pinned: 'Template version',
  prompt_template_values: 'Template values',
  guardrails: 'Guardrails (for the record — a restore keeps the current ones)'
}
const labelOf = (field: string) => FIELD_LABELS[field] ?? field.replace(/_/g, ' ')
const changedWords = (fields: string[] | null | undefined) => (fields ?? []).map(labelOf).join(', ')

/** What the agent as it is now changed against its newest version. */
const currentChanged = computed(() => data.value?.pages[0]?.meta?.current_changed ?? null)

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

// How one changed field is shown: a text is compared line by line, a list by
// what was taken out and put in, anything else as before → after.
type Shown
  = | { kind: 'lines', lines: DiffLine[] }
    | { kind: 'list', removed: string[], added: string[] }
    | { kind: 'sides', old: string, new: string }

function valueWords(val: unknown, field: string): string {
  if (val === null || val === undefined || val === '') return '(none)'
  if (field === 'pipeline' && Array.isArray(val)) return describeSteps(val as PipelineStepDef[])
  if (field === 'collaboration_config' && typeof val === 'object') {
    const config = val as { enabled?: boolean, allowed_agent_ids?: string[] }
    const n = config.allowed_agent_ids?.length ?? 0
    return config.enabled ? `On — can hand work to ${n} agent${n === 1 ? '' : 's'}` : 'Off'
  }
  if (field === 'guardrails' && typeof val === 'object') return guardrailsSentence(val as Partial<GuardrailsConfig>)
  if (typeof val === 'boolean') return val ? 'Yes' : 'No'
  if (typeof val === 'object') return JSON.stringify(val, null, 2)
  return String(val)
}

function shownOf(d: { field: string, old: unknown, new: unknown }): Shown {
  const isText = (v: unknown) => v === null || typeof v === 'string'
  if ((d.field === 'system_prompt' || d.field === 'description') && isText(d.old) && isText(d.new)) {
    return { kind: 'lines', lines: lineDiff((d.old as string | null) ?? '', (d.new as string | null) ?? '') }
  }
  if (d.field === 'tools' && Array.isArray(d.old) && Array.isArray(d.new)) {
    const before = d.old as string[]
    const after = d.new as string[]
    return { kind: 'list', removed: before.filter(t => !after.includes(t)), added: after.filter(t => !before.includes(t)) }
  }
  return { kind: 'sides', old: valueWords(d.old, d.field), new: valueWords(d.new, d.field) }
}
const shownDiffs = computed(() => diffs.value.map(d => ({ field: d.field, shown: shownOf(d) })))
</script>

<template>
  <div>
    <div class="mb-4 space-y-1">
      <p class="text-sm text-muted">
        Now: <strong>version {{ currentVersion }}</strong>
        <span
          v-if="currentChanged?.length"
          data-testid="version-current-changed"
        > &middot; changed {{ changedWords(currentChanged) }}</span>
        <span v-if="total > 0"> &middot; {{ total }} earlier version{{ total === 1 ? '' : 's' }} kept</span>
      </p>
      <p class="text-xs text-muted">
        A version is kept each time the agent changes (the newest 50). Restoring one never changes whether the agent is public{{ multiStep ? '' : ', its guardrails, or which tools it asks before using' }}.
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
              <div class="flex flex-wrap items-center gap-x-2 text-xs text-muted mt-0.5">
                <span data-testid="version-changed">{{ v.changed === null ? 'Oldest version kept' : v.changed.length ? `Changed ${changedWords(v.changed)}` : 'No change' }}</span>
                <span>&middot;</span>
                <span>replaced {{ formatTimeAgo(v.created_at) }}</span>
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
              {{ expandedVersion === v.version ? 'Hide' : 'Compare with now' }}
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
            The same as the agent is now.
          </div>
          <div
            v-else
            class="space-y-3"
            data-testid="version-diff"
          >
            <p class="text-xs text-muted">
              <span class="text-red-600 dark:text-red-400">Red</span>: this version &middot; <span class="text-green-600 dark:text-green-400">green</span>: the agent now.
            </p>
            <div
              v-for="d in shownDiffs"
              :key="d.field"
              class="text-sm"
            >
              <p class="font-medium text-xs uppercase tracking-wide text-muted mb-1">
                {{ labelOf(d.field) }}
              </p>
              <!-- A text: line by line, unchanged stretches folded -->
              <div
                v-if="d.shown.kind === 'lines'"
                class="rounded-lg border border-default text-xs font-mono overflow-x-auto max-h-96 overflow-y-auto"
              >
                <div
                  v-for="(line, i) in d.shown.lines"
                  :key="i"
                  class="px-2 py-0.5 whitespace-pre-wrap break-words"
                  :class="{
                    'bg-red-50 dark:bg-red-950/20 text-red-700 dark:text-red-300': line.kind === 'removed',
                    'bg-green-50 dark:bg-green-950/20 text-green-700 dark:text-green-300': line.kind === 'added',
                    'text-muted': line.kind === 'same',
                    'text-dimmed italic text-center bg-elevated/50': line.kind === 'fold'
                  }"
                >
                  <span class="select-none">{{ line.kind === 'removed' ? '− ' : line.kind === 'added' ? '+ ' : line.kind === 'fold' ? '' : '  ' }}</span>{{ line.kind === 'fold' ? `… ${line.text} …` : line.text }}
                </div>
              </div>
              <!-- A list: what was taken out, what was put in -->
              <div
                v-else-if="d.shown.kind === 'list'"
                class="flex flex-wrap gap-1.5"
              >
                <UBadge
                  v-for="t in d.shown.removed"
                  :key="`-${t}`"
                  color="error"
                  variant="subtle"
                  size="sm"
                  class="font-mono"
                >
                  − {{ t }}
                </UBadge>
                <UBadge
                  v-for="t in d.shown.added"
                  :key="`+${t}`"
                  color="success"
                  variant="subtle"
                  size="sm"
                  class="font-mono"
                >
                  + {{ t }}
                </UBadge>
              </div>
              <div
                v-else
                class="grid grid-cols-2 gap-2 text-xs"
              >
                <div class="rounded-lg bg-red-50 dark:bg-red-950/20 p-2 break-words whitespace-pre-wrap max-h-72 overflow-y-auto">
                  <span class="text-red-600 dark:text-red-400">{{ d.shown.old }}</span>
                </div>
                <div class="rounded-lg bg-green-50 dark:bg-green-950/20 p-2 break-words whitespace-pre-wrap max-h-72 overflow-y-auto">
                  <span class="text-green-600 dark:text-green-400">{{ d.shown.new }}</span>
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
      :subtitle="`Version ${restoreTarget}`"
      confirm-color="primary"
      :description="`The agent goes back to how it was at version ${restoreTarget}. How it is now is kept as a version too, so you can come back to it. Whether the agent is public stays as it is now.`"
      confirm-label="Restore"
      @close="showConfirm = false"
      @confirm="onConfirmRestore"
      @after:leave="restoreTarget = null"
    />
  </div>
</template>
