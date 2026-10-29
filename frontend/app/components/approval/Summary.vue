<script setup lang="ts">
import type { ApprovalSummary } from '~/utils/approvalSummary'
import { REDACTED } from '~/utils/approvalSummary'

// What a tool call waiting for approval will do, under its one-line summary
// (utils/approvalSummary): why it asks — once, in the asker's words — the
// fields that matter, and the call as stored behind "Show details".
const props = defineProps<{
  summary: ApprovalSummary
  /** The stored tool input, for "Show details". */
  input: unknown
  /** Still waiting for a decision: the browser's warning says what to do. */
  asking?: boolean
}>()

const REASON = {
  browser: { icon: 'i-lucide-mouse-pointer-click', title: null, class: 'border-amber-300 bg-amber-50 text-amber-900 dark:border-amber-500/40 dark:bg-amber-500/10 dark:text-amber-200' },
  guardrails: { icon: 'i-lucide-shield-alert', title: 'Guardrails', class: 'border-violet-300 bg-violet-50 text-violet-900 dark:border-violet-500/40 dark:bg-violet-500/10 dark:text-violet-200' },
  other: { icon: 'i-lucide-info', title: null, class: 'border-default bg-muted/40 text-default' }
} as const

const reason = computed(() => props.summary.reason ? { ...REASON[props.summary.reason.source], text: props.summary.reason.text } : null)
const short = computed(() => props.summary.fields.filter(f => !f.long))
const long = computed(() => props.summary.fields.filter(f => f.long))
const raw = computed(() => JSON.stringify(props.input ?? {}, (_k, v) => (v === REDACTED ? 'hidden' : v), 2))
</script>

<template>
  <div class="space-y-3 text-sm">
    <div
      v-if="reason"
      class="flex gap-2 rounded-lg border px-3 py-2"
      :class="reason.class"
      data-testid="approval-reason"
    >
      <UIcon
        :name="reason.icon"
        class="mt-0.5 size-4 shrink-0"
        aria-hidden="true"
      />
      <p class="min-w-0 [overflow-wrap:anywhere]">
        <span
          v-if="reason.title"
          class="font-semibold"
        >{{ reason.title }} · </span>{{ reason.text }}<template v-if="asking && summary.reason?.source === 'browser'">
          Approve only if you want the agent to do it.
        </template>
      </p>
    </div>

    <dl
      v-if="short.length"
      class="grid grid-cols-[max-content_minmax(0,1fr)] gap-x-4 gap-y-1"
    >
      <template
        v-for="f in short"
        :key="f.label"
      >
        <dt class="text-muted">
          {{ f.label }}
        </dt>
        <dd
          class="[overflow-wrap:anywhere]"
          :class="f.mono && 'font-mono text-xs leading-5'"
        >
          {{ f.value }}
        </dd>
      </template>
    </dl>

    <div
      v-for="f in long"
      :key="f.label"
      class="space-y-1"
    >
      <p class="text-xs font-medium text-muted">
        {{ f.label }}
      </p>
      <!-- Focusable: a long body scrolls by keyboard too -->
      <div
        class="max-h-48 overflow-y-auto rounded-lg bg-muted/50 px-3 py-2 whitespace-pre-wrap [overflow-wrap:anywhere]"
        :class="f.mono && 'font-mono text-xs'"
        tabindex="0"
        role="region"
        :aria-label="f.label"
      >
        {{ f.value }}
      </div>
    </div>

    <details class="group text-xs text-muted">
      <summary class="cursor-pointer select-none hover:text-default">
        Show details
      </summary>
      <pre class="mt-2 max-h-48 overflow-y-auto rounded-lg bg-muted/50 p-2 font-mono text-default whitespace-pre-wrap [overflow-wrap:anywhere]">{{ raw }}</pre>
    </details>
  </div>
</template>
