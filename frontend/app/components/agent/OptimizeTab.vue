<script setup lang="ts">
import {
  useApplyOptimizationMutation,
  useDiscardOptimizationMutation,
  useOptimizationQuery,
  useOptimizationsQuery,
  useOptimizePreviewQuery,
  useStartOptimizationMutation
} from '~/queries/useOptimize'
import { useUserQuery } from '~/queries/useUser'
import type { OptimizationStatus } from '~/types/optimize'
import type { BadgeColor } from '~/types/ui'
import { formatTimeAgo } from '~/utils/formatters'
import { getErrorMessage } from '~/utils/error'

const props = defineProps<{ agentId: string }>()
const emit = defineEmits<{ openTab: [tab: string] }>()
const toast = useToast()

const { data: userData } = useUserQuery()
const tierBlocked = computed(() => (userData.value?.data?.tier ?? 'free') === 'free')

const { data: previewData, isLoading: previewLoading, refetch: refetchPreview } = useOptimizePreviewQuery(() => props.agentId)
const preview = computed(() => previewData.value?.data ?? null)
const { data: listData } = useOptimizationsQuery(() => props.agentId)
const history = computed(() => listData.value?.data ?? [])

const selectedId = ref<string | null>(null)
watchEffect(() => {
  if (!selectedId.value && history.value.length) selectedId.value = history.value[0]!.id
})
const { data: detailData } = useOptimizationQuery(() => props.agentId, selectedId)
const opt = computed(() => detailData.value?.data ?? null)
const active = computed(() => opt.value?.status === 'queued' || opt.value?.status === 'running')

// The preview reflects the agent's current state — refresh it when a pass ends.
watch(() => opt.value?.status, (now, before) => {
  if (before && now !== before) refetchPreview()
})

const start = useStartOptimizationMutation(() => props.agentId)
const apply = useApplyOptimizationMutation(() => props.agentId)
const discard = useDiscardOptimizationMutation(() => props.agentId)

const STATUS_COLOR: Record<OptimizationStatus, BadgeColor> = {
  queued: 'info', running: 'info', ready: 'success', applied: 'primary', discarded: 'neutral', failed: 'error'
}
const PHASES = [
  { key: 'baseline', label: 'Current prompt', hint: 'Replaying every test case with the current prompt' },
  { key: 'diagnose', label: 'Diagnose', hint: 'Finding the root causes of the failures' },
  { key: 'propose', label: 'Propose', hint: 'Writing two revisions as targeted edits' },
  { key: 'evaluate', label: 'Test revisions', hint: 'Replaying every case with each revision' },
  { key: 'confirm', label: 'Confirm', hint: 'Re-checking changed outcomes — answers vary run to run' }
] as const
const phaseIndex = computed(() => PHASES.findIndex(p => p.key === opt.value?.phase))
const progressPct = computed(() => {
  const p = opt.value?.progress
  return p && p.total ? Math.round((100 * p.done) / p.total) : 0
})

const failingCount = computed(() => Object.values(opt.value?.baseline ?? {}).filter(r => r.passed === false).length)

async function onStart() {
  try {
    const res = await start.mutateAsync()
    selectedId.value = res.data.id
    toast.add({ title: 'Optimization started', description: 'This takes a few minutes. You can leave this page.', color: 'success' })
  } catch (err: unknown) {
    toast.add({ title: 'Could not start', description: getErrorMessage(err), color: 'error' })
  }
}

async function onApply(candidate: number, prompt?: string) {
  if (!opt.value) return
  try {
    const res = await apply.mutateAsync({ optId: opt.value.id, candidate, prompt })
    toast.add({
      title: `Applied as version ${res.data.agent_version}`,
      description: 'The previous prompt is in Version History if you want it back.',
      color: 'success'
    })
  } catch (err: unknown) {
    toast.add({ title: 'Could not apply', description: getErrorMessage(err), color: 'error' })
  }
}

async function onDiscard() {
  if (!opt.value) return
  try {
    await discard.mutateAsync(opt.value.id)
  } catch (err: unknown) {
    toast.add({ title: 'Failed', description: getErrorMessage(err), color: 'error' })
  }
}
</script>

<template>
  <div
    v-if="tierBlocked"
    class="flex flex-col items-center justify-center gap-3 rounded-xl border border-default bg-muted/20 p-8 text-center"
  >
    <UIcon
      name="i-lucide-lock"
      class="size-8 text-muted"
    />
    <div>
      <p class="text-sm font-semibold">
        Upgrade to Pro
      </p>
      <p class="text-xs text-muted mt-1">
        Let the agent learn a better prompt from its thumbs-down answers and failing evals.
      </p>
    </div>
    <UButton
      to="/settings/billing"
      size="sm"
    >
      View Plans
    </UButton>
  </div>

  <div
    v-else
    class="space-y-5"
  >
    <div>
      <p class="text-xs text-muted max-w-3xl">
        Learns from what went wrong — thumbs-down answers and failing eval cases — proposes edits to the system
        prompt, and proves them: every case is replayed with the current prompt and with each revision, including
        the answers that already work, so you see what gets fixed and what gets worse before you apply anything.
      </p>
    </div>

    <!-- Preview / start -->
    <div
      v-if="previewLoading"
      class="h-32 rounded-xl bg-muted/30 animate-pulse"
    />
    <div
      v-else-if="preview && !active"
      class="rounded-xl border border-default p-4 space-y-3"
    >
      <div class="grid grid-cols-2 md:grid-cols-4 gap-3">
        <div>
          <p class="text-lg font-semibold tabular-nums">
            {{ preview.cases.fix }}
          </p>
          <p class="text-xs text-muted">
            to fix (👎 runs, failing evals)
          </p>
        </div>
        <div>
          <p class="text-lg font-semibold tabular-nums">
            {{ preview.cases.keep }}
          </p>
          <p class="text-xs text-muted">
            to protect (👍 runs, passing evals)
          </p>
        </div>
        <div>
          <p class="text-lg font-semibold tabular-nums">
            ≈ {{ preview.credits.typical }}
          </p>
          <p class="text-xs text-muted">
            credits (up to {{ preview.credits.max }} reserved, unused returned)
          </p>
        </div>
        <div>
          <p
            class="text-sm font-medium truncate"
            :title="preview.models.optimizer"
          >
            {{ preview.models.optimizer }}
          </p>
          <p class="text-xs text-muted">
            optimizer · judge {{ preview.models.judge }}
          </p>
        </div>
      </div>

      <UAlert
        v-for="b in preview.blockers"
        :key="b.code"
        color="warning"
        variant="subtle"
        icon="i-lucide-circle-alert"
        :title="b.message"
      />
      <UAlert
        v-for="(w, i) in preview.warnings"
        :key="i"
        color="neutral"
        variant="subtle"
        icon="i-lucide-info"
        :description="w"
      />

      <div class="flex flex-wrap items-center justify-between gap-2">
        <p class="text-xs text-muted">
          {{ preview.used_today }}/{{ preview.daily_limit }} today · takes a few minutes · you'll get a notification
        </p>
        <UButton
          icon="i-lucide-wand-sparkles"
          :disabled="!preview.can_start"
          :loading="start.isPending.value"
          @click="onStart"
        >
          Optimize agent
        </UButton>
      </div>
    </div>

    <!-- Running -->
    <div
      v-if="opt && active"
      class="rounded-xl border border-primary/40 bg-primary/5 p-4 space-y-3"
    >
      <div class="flex items-center justify-between gap-2">
        <p class="text-sm font-medium">
          Optimizing…
          <span class="text-muted font-normal">{{ PHASES[phaseIndex]?.hint }}</span>
        </p>
        <UButton
          size="xs"
          variant="ghost"
          color="neutral"
          :loading="discard.isPending.value"
          @click="onDiscard"
        >
          Stop
        </UButton>
      </div>
      <div class="flex flex-wrap gap-1.5">
        <UBadge
          v-for="(p, i) in PHASES"
          :key="p.key"
          :color="i < phaseIndex ? 'success' : i === phaseIndex ? 'primary' : 'neutral'"
          :variant="i === phaseIndex ? 'solid' : 'subtle'"
          size="sm"
        >
          {{ p.label }}
        </UBadge>
      </div>
      <UProgress
        v-if="opt.progress?.total"
        :model-value="progressPct"
      />
      <p
        v-if="opt.progress?.total"
        class="text-xs text-muted tabular-nums"
      >
        {{ opt.progress.done }}/{{ opt.progress.total }} · {{ opt.credits_used }} credits so far
      </p>
    </div>

    <!-- Result -->
    <div
      v-if="opt && !active"
      class="space-y-4"
    >
      <div class="flex flex-wrap items-center justify-between gap-2">
        <div class="flex items-center gap-2">
          <UBadge
            :color="STATUS_COLOR[opt.status]"
            variant="subtle"
          >
            {{ opt.status }}
          </UBadge>
          <span class="text-xs text-muted">
            {{ formatTimeAgo(opt.created_at) }} · {{ opt.credits_used }} credits · prompt v{{ opt.base_version }}
          </span>
        </div>
        <UButton
          v-if="opt.status === 'ready'"
          size="xs"
          variant="ghost"
          color="neutral"
          icon="i-lucide-x"
          :loading="discard.isPending.value"
          @click="onDiscard"
        >
          Dismiss
        </UButton>
      </div>

      <UAlert
        v-if="opt.status === 'failed'"
        color="error"
        variant="subtle"
        icon="i-lucide-circle-x"
        :title="opt.error_message || 'The optimization failed.'"
      />
      <UAlert
        v-else-if="opt.status === 'applied'"
        color="primary"
        variant="subtle"
        icon="i-lucide-check"
        :title="`Applied as version ${opt.applied_version}.`"
        :actions="[{ label: 'Version History', variant: 'link', onClick: () => emit('openTab', 'versions') }]"
      />
      <UAlert
        v-else-if="opt.summary"
        :color="opt.recommended !== null ? 'success' : 'neutral'"
        variant="subtle"
        icon="i-lucide-clipboard-check"
        :title="opt.summary"
      />

      <!-- Diagnosis -->
      <div
        v-if="opt.diagnosis?.causes?.length || opt.diagnosis?.suggestions?.length"
        class="space-y-2"
      >
        <p
          v-if="opt.diagnosis.causes.length"
          class="text-xs font-medium text-muted"
        >
          Why it fails ({{ failingCount }} failing case{{ failingCount === 1 ? '' : 's' }} with the current prompt)
        </p>
        <div
          v-if="opt.diagnosis.causes.length"
          class="grid grid-cols-1 md:grid-cols-2 gap-2"
        >
          <div
            v-for="(c, i) in opt.diagnosis.causes"
            :key="i"
            class="rounded-lg border border-default p-3 space-y-1"
          >
            <p class="text-sm font-medium">
              {{ c.title }}
            </p>
            <p class="text-xs text-muted">
              {{ c.explanation }}
            </p>
            <p
              v-if="c.cases.length"
              class="text-xs text-muted"
            >
              Cases: {{ c.cases.join(', ') }}
            </p>
          </div>
        </div>
        <div
          v-if="opt.diagnosis.suggestions?.length"
          class="rounded-lg bg-muted/30 p-3 space-y-1"
        >
          <p class="text-xs font-medium">
            Beyond the prompt
          </p>
          <p
            v-for="(s, i) in opt.diagnosis.suggestions"
            :key="i"
            class="text-xs text-muted"
          >
            <UBadge
              size="xs"
              variant="outline"
              color="neutral"
              class="mr-1"
            >
              {{ s.type }}
            </UBadge>{{ s.text }}
          </p>
        </div>
      </div>

      <!-- Candidates -->
      <AgentOptimizeCandidateCard
        v-for="(cand, i) in opt.candidates || []"
        :key="i"
        :candidate="cand"
        :index="i"
        :recommended="opt.recommended === i"
        :cases="opt.cases || []"
        :baseline="opt.baseline || {}"
        :base-prompt="opt.base_prompt || ''"
        :causes="opt.diagnosis?.causes || []"
        :can-apply="opt.status === 'ready'"
        :applying="apply.isPending.value"
        @apply="onApply"
      />
    </div>

    <!-- History -->
    <div
      v-if="history.length > 1"
      class="space-y-1"
    >
      <p class="text-xs font-medium text-muted">
        Earlier optimizations
      </p>
      <button
        v-for="h in history"
        :key="h.id"
        class="w-full flex items-center gap-2 rounded-md px-2.5 py-1.5 text-left text-xs hover:bg-muted/40"
        :class="{ 'bg-muted/40': selectedId === h.id }"
        @click="selectedId = h.id"
      >
        <UBadge
          :color="STATUS_COLOR[h.status]"
          variant="subtle"
          size="xs"
        >
          {{ h.status }}
        </UBadge>
        <span class="flex-1 truncate text-muted">{{ h.summary || h.error_message || '…' }}</span>
        <span class="text-muted shrink-0">{{ formatTimeAgo(h.created_at) }}</span>
      </button>
    </div>
  </div>
</template>
