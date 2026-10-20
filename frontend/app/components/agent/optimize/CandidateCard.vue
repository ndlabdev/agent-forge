<script setup lang="ts">
import type { CaseResult, OptimizeCandidate, OptimizeCase } from '~/types/optimize'
import type { BadgeColor } from '~/types/ui'
import { lineDiff } from '~/utils/lineDiff'

const props = defineProps<{
  candidate: OptimizeCandidate
  index: number
  recommended: boolean
  cases: OptimizeCase[]
  baseline: Record<string, CaseResult>
  basePrompt: string
  causes: { title: string }[]
  canApply: boolean
  applying: boolean
}>()

const emit = defineEmits<{
  apply: [index: number, prompt?: string]
}>()

const showDiff = ref(false)
const showDropped = ref(false)
const expanded = ref<string | null>(null)
const editOpen = ref(false)
const editedPrompt = ref('')
const confirmOpen = ref(false)
const failingCount = computed(() => props.cases.filter(c => c.kind === 'fix').length)

const STRATEGY: Record<string, string> = { minimal: 'Minimal revision', thorough: 'Thorough revision' }
const OP_COLOR: Record<string, BadgeColor> = { add: 'success', replace: 'info', remove: 'error' }

const lengthDelta = computed(() => props.candidate.prompt.length - props.basePrompt.length)
const diff = computed(() => (showDiff.value ? lineDiff(props.basePrompt, props.candidate.prompt) : []))

interface Row {
  c: OptimizeCase
  before: CaseResult | undefined
  after: CaseResult | undefined
  change: { label: string, color: BadgeColor } | null
}

const rows = computed<Row[]>(() =>
  props.cases.map((c) => {
    const before = props.baseline[c.id]
    const after = props.candidate.results?.[c.id]
    let change: Row['change'] = null
    if (before?.passed != null && after?.passed != null && before.passed !== after.passed) {
      if (after.confirmed === false) change = { label: 'Didn\'t hold', color: 'neutral' }
      else if (after.passed) change = { label: 'Fixed', color: 'success' }
      else change = { label: 'Regression', color: 'error' }
    }
    return { c, before, after, change }
  })
)

function verdict(r?: CaseResult) {
  if (!r) return { icon: 'i-lucide-minus', cls: 'text-muted', label: 'not run' }
  if (r.passed === null) return { icon: 'i-lucide-circle-alert', cls: 'text-warning', label: r.error || 'error' }
  return r.passed
    ? { icon: 'i-lucide-circle-check', cls: 'text-success', label: 'pass' }
    : { icon: 'i-lucide-circle-x', cls: 'text-error', label: 'fail' }
}

function openEdit() {
  editedPrompt.value = props.candidate.prompt
  editOpen.value = true
}

function onApply() {
  if (props.recommended) emit('apply', props.index)
  else confirmOpen.value = true
}
</script>

<template>
  <div
    class="rounded-xl border p-4 space-y-4"
    :class="recommended ? 'border-primary bg-primary/5' : 'border-default'"
  >
    <div class="flex flex-wrap items-start justify-between gap-2">
      <div class="min-w-0">
        <div class="flex items-center gap-2">
          <h3 class="text-sm font-semibold">
            {{ STRATEGY[candidate.strategy] || candidate.strategy || `Revision ${index + 1}` }}
          </h3>
          <UBadge
            v-if="recommended"
            color="primary"
            size="xs"
            icon="i-lucide-sparkles"
          >
            Recommended
          </UBadge>
          <UBadge
            v-else-if="!candidate.rejected"
            color="neutral"
            variant="outline"
            size="xs"
          >
            Not recommended
          </UBadge>
        </div>
        <p class="text-xs text-muted mt-0.5">
          {{ candidate.summary }}
        </p>
      </div>
      <div
        v-if="!candidate.rejected && canApply"
        class="flex gap-2"
      >
        <UButton
          size="xs"
          variant="outline"
          icon="i-lucide-pencil"
          @click="openEdit"
        >
          Edit &amp; apply
        </UButton>
        <!-- Not recommended: a quiet button, and a confirmation that says why -->
        <UButton
          size="xs"
          :color="recommended ? 'primary' : 'neutral'"
          :variant="recommended ? 'solid' : 'outline'"
          icon="i-lucide-check"
          :loading="applying"
          @click="onApply"
        >
          {{ recommended ? 'Apply' : 'Apply anyway' }}
        </UButton>
      </div>
    </div>

    <UAlert
      v-if="candidate.rejected"
      color="warning"
      variant="subtle"
      icon="i-lucide-ban"
      :title="`Not tested: ${candidate.rejected}`"
    />

    <!-- Score -->
    <div
      v-else-if="candidate.results"
      class="grid grid-cols-2 sm:grid-cols-4 gap-2"
    >
      <div class="rounded-lg bg-success/10 px-3 py-2">
        <p class="text-lg font-semibold tabular-nums text-success">
          {{ candidate.fixed ?? 0 }}
        </p>
        <p class="text-xs text-muted">
          fixed (confirmed)
        </p>
      </div>
      <div
        class="rounded-lg px-3 py-2"
        :class="candidate.regressed ? 'bg-error/10' : 'bg-muted/40'"
      >
        <p
          class="text-lg font-semibold tabular-nums"
          :class="candidate.regressed ? 'text-error' : ''"
        >
          {{ candidate.regressed ?? 0 }}
        </p>
        <p class="text-xs text-muted">
          regressions
        </p>
      </div>
      <div class="rounded-lg bg-muted/40 px-3 py-2">
        <p class="text-lg font-semibold tabular-nums">
          {{ candidate.noise ?? 0 }}
        </p>
        <p class="text-xs text-muted">
          changes that didn't hold
        </p>
      </div>
      <div class="rounded-lg bg-muted/40 px-3 py-2">
        <p class="text-lg font-semibold tabular-nums">
          {{ lengthDelta >= 0 ? '+' : '' }}{{ lengthDelta }}
        </p>
        <p class="text-xs text-muted">
          prompt characters
        </p>
      </div>
    </div>

    <!-- Edits -->
    <div class="space-y-2">
      <p class="text-xs font-medium text-muted">
        Changes ({{ candidate.edits.length }})
      </p>
      <div
        v-for="(e, i) in candidate.edits"
        :key="i"
        class="rounded-lg border border-default p-2.5 space-y-1.5 text-xs"
      >
        <div class="flex flex-wrap items-center gap-1.5">
          <UBadge
            :color="OP_COLOR[e.op] || 'neutral'"
            variant="subtle"
            size="xs"
          >
            {{ e.op }}
          </UBadge>
          <span class="text-default">{{ e.why }}</span>
          <UBadge
            v-for="ci in e.causes || []"
            :key="ci"
            variant="outline"
            size="xs"
            color="neutral"
          >
            {{ causes[ci]?.title || `cause ${ci + 1}` }}
          </UBadge>
        </div>
        <p
          v-if="e.old"
          class="whitespace-pre-wrap rounded bg-error/10 px-2 py-1 line-through text-error/90"
        >
          {{ e.old }}
        </p>
        <p
          v-if="e.new"
          class="whitespace-pre-wrap rounded bg-success/10 px-2 py-1 text-default"
        >
          {{ e.new }}
        </p>
      </div>
      <button
        v-if="candidate.dropped.length"
        class="text-xs text-muted hover:text-default"
        @click="showDropped = !showDropped"
      >
        {{ showDropped ? 'Hide' : 'Show' }} {{ candidate.dropped.length }} change(s) the guards rejected
      </button>
      <div
        v-if="showDropped"
        class="space-y-1"
      >
        <p
          v-for="(d, i) in candidate.dropped"
          :key="i"
          class="text-xs text-muted"
        >
          <span class="font-medium">{{ d.reason }}:</span> {{ (d.new || d.old || '').slice(0, 160) }}
        </p>
      </div>
      <UButton
        size="xs"
        variant="ghost"
        icon="i-lucide-diff"
        @click="showDiff = !showDiff"
      >
        {{ showDiff ? 'Hide' : 'Show' }} full prompt diff
      </UButton>
      <div
        v-if="showDiff"
        class="max-h-96 overflow-auto rounded-lg border border-default bg-muted/20 p-2 font-mono text-xs"
      >
        <div
          v-for="(l, i) in diff"
          :key="i"
          class="whitespace-pre-wrap px-1"
          :class="l.kind === 'added' ? 'bg-success/15 text-default' : l.kind === 'removed' ? 'bg-error/15 line-through text-muted' : l.kind === 'fold' ? 'text-dimmed italic text-center' : 'text-muted'"
        >
          {{ l.kind === 'added' ? '+ ' : l.kind === 'removed' ? '− ' : l.kind === 'fold' ? '' : '  ' }}{{ l.kind === 'fold' ? `… ${l.text} …` : (l.text || ' ') }}
        </div>
      </div>
    </div>

    <!-- Cases before / after -->
    <div
      v-if="candidate.results"
      class="space-y-1"
    >
      <p class="text-xs font-medium text-muted">
        Test cases: current prompt → this revision
      </p>
      <div class="divide-y divide-default rounded-lg border border-default">
        <div
          v-for="r in rows"
          :key="r.c.id"
          class="text-xs"
        >
          <button
            class="w-full flex items-center gap-2 px-2.5 py-2 text-left hover:bg-muted/30"
            @click="expanded = expanded === r.c.id ? null : r.c.id"
          >
            <UBadge
              :color="r.c.kind === 'fix' ? 'warning' : 'neutral'"
              variant="subtle"
              size="xs"
            >
              {{ r.c.kind === 'fix' ? 'to fix' : 'keep' }}
            </UBadge>
            <span class="flex-1 truncate">{{ r.c.task }}</span>
            <UIcon
              :name="verdict(r.before).icon"
              :class="verdict(r.before).cls"
              class="size-4 shrink-0"
            />
            <UIcon
              name="i-lucide-arrow-right"
              class="size-3 text-muted shrink-0"
            />
            <UIcon
              :name="verdict(r.after).icon"
              :class="verdict(r.after).cls"
              class="size-4 shrink-0"
            />
            <UBadge
              v-if="r.change"
              :color="r.change.color"
              variant="subtle"
              size="xs"
              class="shrink-0"
            >
              {{ r.change.label }}
            </UBadge>
          </button>
          <div
            v-if="expanded === r.c.id"
            class="grid grid-cols-1 md:grid-cols-2 gap-2 px-2.5 pb-2.5"
          >
            <div
              v-for="[label, res] in ([['Current prompt', r.before], ['This revision', r.after]] as const)"
              :key="label"
              class="space-y-1"
            >
              <p class="font-medium text-muted">
                {{ label }} · {{ verdict(res).label }}
              </p>
              <p
                v-if="res?.detail"
                class="text-muted italic"
              >
                {{ res.detail }}
              </p>
              <p
                v-if="res?.dry_run?.length"
                class="text-muted"
              >
                Not executed (dry run): {{ res.dry_run.join(', ') }}
              </p>
              <pre class="max-h-56 overflow-auto whitespace-pre-wrap rounded bg-muted/30 p-2 font-sans">{{ res?.output || res?.error || '—' }}</pre>
            </div>
          </div>
        </div>
      </div>
    </div>

    <UModal
      v-model:open="editOpen"
      title="Edit the revised prompt"
      description="Saved as a new agent version; the current one stays in Version History."
      :ui="{ content: 'sm:max-w-3xl' }"
    >
      <template #body>
        <UTextarea
          v-model="editedPrompt"
          :rows="18"
          autoresize
          :maxrows="30"
          class="w-full font-mono text-xs"
        />
      </template>
      <template #footer>
        <div class="flex w-full justify-end gap-2">
          <UButton
            variant="ghost"
            @click="editOpen = false"
          >
            Cancel
          </UButton>
          <UButton
            :disabled="!editedPrompt.trim()"
            :loading="applying"
            @click="emit('apply', index, editedPrompt); editOpen = false"
          >
            Apply
          </UButton>
        </div>
      </template>
    </UModal>

    <UModal
      v-model:open="confirmOpen"
      title="Apply a revision that isn't recommended?"
      :description="(candidate.regressed ?? 0) > 0
        ? `It made ${candidate.regressed} case(s) that worked before worse.`
        : `It reliably fixed ${candidate.fixed ?? 0} of ${failingCount} failing case(s).`"
    >
      <template #footer>
        <div class="flex w-full justify-end gap-2">
          <UButton
            variant="ghost"
            @click="confirmOpen = false"
          >
            Cancel
          </UButton>
          <UButton
            color="warning"
            :loading="applying"
            @click="emit('apply', index); confirmOpen = false"
          >
            Apply anyway
          </UButton>
        </div>
      </template>
    </UModal>
  </div>
</template>
