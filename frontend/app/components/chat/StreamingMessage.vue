<script setup lang="ts">
import { renderMarkdown } from '~/composables/useMarkdown'
import type { RunEvent } from '~/types/run'

const props = defineProps<{
  text: string
  events?: RunEvent[]
  runId?: string | null
}>()

interface ToolActivity {
  key: string
  name: string
  status: 'running' | 'done' | 'error'
}

const toolActivities = computed<ToolActivity[]>(() => {
  const map = new Map<string, ToolActivity>()
  for (const e of props.events ?? []) {
    if (e.event === 'tool_call') {
      const name = String(e.data.tool ?? '')
      const step = Number(e.data.step ?? 0)
      const key = `${step}:${name}`
      if (!map.has(key)) {
        map.set(key, { key, name, status: 'running' })
      }
    } else if (e.event === 'tool_result') {
      const name = String(e.data.tool ?? '')
      const step = Number(e.data.step ?? 0)
      const key = `${step}:${name}`
      const existing = map.get(key)
      if (existing) {
        existing.status = e.data.ok === false ? 'error' : 'done'
      }
    }
  }
  return Array.from(map.values())
})

const lastStep = computed(() => {
  const events = props.events ?? []
  for (let i = events.length - 1; i >= 0; i--) {
    const e = events[i]
    if (e && e.event === 'step_start') return Number(e.data.step ?? 0)
  }
  return 0
})

// Deep Research turns report phases instead of tool calls.
const researchEvents = computed(() => (props.events ?? []).filter(e => e.event === 'research_progress'))
const researchPhases = computed(() => {
  const seen = new Map<string, string>()
  for (const e of researchEvents.value) seen.set(String(e.data.phase ?? ''), String(e.data.message ?? ''))
  return [...seen.entries()].map(([phase, message]) => ({ phase, message, label: RESEARCH_PHASE_LABELS[phase] ?? phase }))
})

// A multi-step agent reports its steps as they start and finish.
interface StepProgress { step: number, label: string, status: 'running' | 'done' | 'failed' | 'skipped' }
const pipelineSteps = computed<StepProgress[]>(() => {
  const rows: StepProgress[] = []
  for (const e of props.events ?? []) {
    if (e.event !== 'pipeline_progress') continue
    const step = Number(e.data.step ?? 0)
    if (e.data.event === 'step_start') {
      const label = e.data.parallel ? `Step ${step} · ${e.data.branches} agents in parallel` : `Step ${step}`
      rows.push({ step, label, status: 'running' })
    } else if (e.data.event === 'step_done') {
      const status = String(e.data.status ?? '')
      const open = rows.findLast(r => r.step === step && r.status === 'running')
      const outcome = ['success', 'approved'].includes(status) ? 'done' : 'failed'
      if (status === 'skipped') {
        // Its condition wasn't met: the run goes on below it.
        rows.push({ step, label: `Step ${step} · skipped (condition not met)`, status: 'skipped' })
      } else if (open) {
        open.status = outcome
      } else {
        // An approval: it only reports once it is decided.
        rows.push({ step, label: `Step ${step} · approval ${status}`, status: outcome })
      }
    }
  }
  return rows
})

const hasText = computed(() => props.text.length > 0)
const renderedHtml = computed(() => renderMarkdown(citationsToHtml(props.text)))

// Status label for the footer
const statusLabel = computed(() => {
  if (hasText.value) return 'Generating…'
  const lastResearch = researchEvents.value.at(-1)
  if (lastResearch) return `${String(lastResearch.data.message ?? 'Researching')}…`
  const running = toolActivities.value.find(t => t.status === 'running')
  if (running) return `Using ${running.name}…`
  const step = pipelineSteps.value.findLast(s => s.status === 'running')
  if (step) return `Working on ${step.label.toLowerCase()}…`
  return 'Thinking…'
})

function toolIcon(t: ToolActivity): string {
  if (t.status === 'running') return 'i-lucide-loader-2'
  if (t.status === 'error') return 'i-lucide-circle-x'
  return 'i-lucide-circle-check'
}

function toolIconClass(t: ToolActivity): string {
  if (t.status === 'running') return 'size-3 animate-spin text-muted'
  if (t.status === 'error') return 'size-3 text-error'
  return 'size-3 text-success'
}
</script>

<template>
  <div class="flex gap-3 flex-row">
    <div class="flex items-center justify-center size-8 rounded-full shrink-0 mt-1 bg-elevated text-muted">
      <UIcon
        name="i-lucide-bot"
        class="size-4"
      />
    </div>
    <div class="max-w-[80%] space-y-1.5 flex-1">
      <!-- Browser Agent: the page it's on right now -->
      <RunBrowserLive
        v-if="runId"
        :run-id="runId"
        :events="events ?? []"
        class="max-w-xl"
      />
      <!-- Tool activity timeline (only when there's any tool action or no text yet) -->
      <div
        v-if="toolActivities.length > 0"
        class="rounded-lg bg-elevated/60 border border-default px-3 py-2 space-y-1"
      >
        <div
          v-for="t in toolActivities"
          :key="t.key"
          class="flex items-center gap-1.5 text-xs"
          :class="t.status === 'error' ? 'text-error' : 'text-default'"
        >
          <UIcon
            :name="toolIcon(t)"
            :class="toolIconClass(t)"
          />
          <span class="font-mono">{{ t.name }}</span>
        </div>
      </div>

      <!-- A multi-step agent: its steps so far -->
      <div
        v-if="pipelineSteps.length > 0"
        class="rounded-lg bg-elevated/60 border border-default px-3 py-2 space-y-1"
        data-testid="chat-pipeline-steps"
      >
        <div
          v-for="(s, i) in pipelineSteps"
          :key="i"
          class="flex items-center gap-1.5 text-xs"
          :class="s.status === 'failed' ? 'text-error' : s.status === 'skipped' ? 'text-muted' : 'text-default'"
        >
          <UIcon
            :name="s.status === 'running' ? 'i-lucide-loader-2' : s.status === 'failed' ? 'i-lucide-circle-x' : s.status === 'skipped' ? 'i-lucide-corner-down-right' : 'i-lucide-circle-check'"
            :class="s.status === 'running' ? 'size-3 animate-spin text-muted' : s.status === 'failed' ? 'size-3 text-error' : s.status === 'skipped' ? 'size-3 text-muted' : 'size-3 text-success'"
          />
          <span>{{ s.label }}</span>
        </div>
      </div>

      <!-- Deep Research progress -->
      <div
        v-if="researchPhases.length > 0"
        class="rounded-lg bg-teal-50/60 dark:bg-teal-950/20 border border-teal-200 dark:border-teal-900/50 px-3 py-2 space-y-1"
      >
        <p class="text-xs font-semibold text-teal-700 dark:text-teal-300 flex items-center gap-1.5">
          <UIcon
            name="i-lucide-telescope"
            class="size-3.5"
          />
          Deep research · usually 1–5 minutes, you can leave this page
        </p>
        <div
          v-for="(p, i) in researchPhases"
          :key="p.phase"
          class="flex items-center gap-1.5 text-xs"
        >
          <UIcon
            :name="i === researchPhases.length - 1 ? 'i-lucide-loader-2' : 'i-lucide-circle-check'"
            :class="i === researchPhases.length - 1 ? 'size-3 animate-spin text-muted' : 'size-3 text-success'"
          />
          <span class="font-medium">{{ p.label }}</span>
          <span class="text-muted truncate">{{ p.message }}</span>
        </div>
      </div>

      <!-- Streaming text bubble — only render when there is actual text -->
      <div
        v-if="hasText"
        class="markdown-body rounded-lg px-3 py-2 text-sm break-words bg-elevated text-default"
        data-testid="streaming-text"
        v-html="renderedHtml + '<span class=&quot;streaming-cursor&quot;>▋</span>'"
      />

      <!-- Footer status line -->
      <div class="flex items-center gap-1.5 text-[11px] text-muted px-1">
        <UIcon
          name="i-lucide-loader-2"
          class="size-3 animate-spin"
        />
        <span>{{ statusLabel }}</span>
        <span
          v-if="lastStep > 0"
          class="text-muted/60"
        >· step {{ lastStep }}</span>
      </div>
    </div>
  </div>
</template>

<style scoped>
.streaming-cursor {
  display: inline-block;
  animation: blink 1s steps(2, start) infinite;
  margin-left: 1px;
  opacity: 0.7;
}
@keyframes blink {
  to { visibility: hidden; }
}

.markdown-body :deep(p) {
  margin: 0;
}
.markdown-body :deep(p + p),
.markdown-body :deep(p + ul),
.markdown-body :deep(p + ol),
.markdown-body :deep(p + pre),
.markdown-body :deep(p + blockquote),
.markdown-body :deep(ul + p),
.markdown-body :deep(ol + p) {
  margin-top: 0.5rem;
}
.markdown-body :deep(h1),
.markdown-body :deep(h2),
.markdown-body :deep(h3),
.markdown-body :deep(h4) {
  font-weight: 600;
  margin: 0.75rem 0 0.375rem;
  line-height: 1.3;
}
.markdown-body :deep(h1) { font-size: 1.1rem; }
.markdown-body :deep(h2) { font-size: 1.05rem; }
.markdown-body :deep(h3) { font-size: 1rem; }
.markdown-body :deep(h4) { font-size: 0.9rem; }
.markdown-body :deep(ul),
.markdown-body :deep(ol) {
  margin: 0.25rem 0;
  padding-left: 1.25rem;
}
.markdown-body :deep(ul) { list-style: disc; }
.markdown-body :deep(ol) { list-style: decimal; }
.markdown-body :deep(li) { margin: 0.125rem 0; }
.markdown-body :deep(strong) { font-weight: 600; }
.markdown-body :deep(em) { font-style: italic; }
.markdown-body :deep(code) {
  background: rgb(0 0 0 / 0.05);
  padding: 0.1rem 0.3rem;
  border-radius: 0.25rem;
  font-family: ui-monospace, SFMono-Regular, Menlo, monospace;
  font-size: 0.85em;
}
.dark .markdown-body :deep(code) {
  background: rgb(255 255 255 / 0.08);
}
.markdown-body :deep(pre) {
  background: rgb(15 23 42);
  color: rgb(226 232 240);
  padding: 0.75rem;
  border-radius: 0.5rem;
  overflow-x: auto;
  margin: 0.5rem 0;
}
.markdown-body :deep(pre code) {
  background: transparent;
  padding: 0;
  color: inherit;
  font-size: 0.8rem;
  line-height: 1.5;
}
</style>
