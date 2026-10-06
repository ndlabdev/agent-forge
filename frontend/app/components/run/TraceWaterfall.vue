<script setup lang="ts">
import type { RunOut } from '~/types/run'
import { formatDuration } from '~/utils/formatters'

const props = defineProps<{ run: RunOut }>()

interface Bar { key: string, label: string, kind: 'model' | 'tool', start: number, dur: number, error: boolean, detail: string }

const open = ref(false)

// The same layout the exported OpenTelemetry trace uses (backend core/tracing.py):
// recorded start times when present, otherwise steps laid out in order.
const timeline = computed(() => {
  const r = props.run
  const t0 = Date.parse(r.started_at ?? r.created_at)
  const bars: Bar[] = []
  let cursor = t0
  for (const [i, s] of (r.steps ?? []).entries()) {
    const start = s.started_at ?? cursor
    const dur = s.latency_ms ?? 0
    const tokens = (s.input_tokens ?? 0) + (s.output_tokens ?? 0)
    bars.push({
      key: `s${i}`, label: `Model call · step ${s.step}`, kind: 'model', start: start - t0, dur, error: false,
      detail: `${s.model} · ${tokens.toLocaleString()} tokens${s.cache_read_tokens ? ` (${s.cache_read_tokens.toLocaleString()} cached)` : ''}`
    })
    let tc = start + dur
    for (const [j, call] of (s.tool_calls ?? []).entries()) {
      const ts = call.started_at ?? tc
      const td = call.duration_ms ?? 0
      bars.push({ key: `s${i}t${j}`, label: call.name, kind: 'tool', start: ts - t0, dur: td, error: call.is_error, detail: call.is_error ? 'error' : 'ok' })
      tc = ts + td
    }
    cursor = Math.max(tc, start + dur)
  }
  const end = Math.max(r.duration_ms ?? 0, ...bars.map(b => b.start + b.dur), 1)
  return { bars, total: end, hasTimings: (r.steps ?? []).some(s => s.started_at) }
})

function pct(ms: number) {
  return `${Math.max(0, Math.min(100, (ms / timeline.value.total) * 100))}%`
}
</script>

<template>
  <div
    class="rounded-xl border border-default bg-default overflow-hidden"
    data-testid="trace-waterfall"
  >
    <button
      class="w-full flex items-center gap-2 px-5 py-3 bg-elevated/50 text-left"
      @click="open = !open"
    >
      <UIcon
        name="i-lucide-gantt-chart"
        class="size-4 text-emerald-600 dark:text-emerald-400"
      />
      <span class="text-sm font-semibold">Trace</span>
      <span class="text-[11px] text-muted">
        {{ timeline.bars.length }} {{ timeline.bars.length === 1 ? 'span' : 'spans' }} · {{ formatDuration(timeline.total) }}
      </span>
      <UIcon
        :name="open ? 'i-lucide-chevron-up' : 'i-lucide-chevron-down'"
        class="size-4 ml-auto text-muted"
      />
    </button>
    <div
      v-if="open"
      class="p-4 sm:p-5 space-y-1.5"
    >
      <p
        v-if="!timeline.hasTimings"
        class="text-xs text-muted mb-2"
      >
        This run is older than trace timings: steps are shown in order, tool durations aren't known.
      </p>
      <div
        v-for="b in timeline.bars"
        :key="b.key"
        class="grid grid-cols-[minmax(0,10rem)_1fr] sm:grid-cols-[minmax(0,14rem)_1fr] items-center gap-3 text-xs"
      >
        <div
          class="min-w-0 flex items-baseline gap-2"
          :class="b.kind === 'tool' ? 'pl-4 text-muted' : 'font-medium'"
          :title="`${b.label} — ${b.detail}`"
        >
          <span class="truncate">{{ b.label }}</span>
          <span class="ml-auto shrink-0 text-[10px] font-normal text-muted tabular-nums">{{ formatDuration(b.dur) }}</span>
        </div>
        <div class="relative h-5 rounded bg-muted/30">
          <div
            class="absolute top-0.5 bottom-0.5 rounded min-w-[3px]"
            :class="b.error ? 'bg-error' : b.kind === 'model' ? 'bg-primary' : 'bg-emerald-500'"
            :style="{ left: pct(b.start), width: pct(b.dur) }"
            :title="`${b.label}: ${formatDuration(b.dur)} — ${b.detail}`"
          />
        </div>
      </div>
      <p class="text-[11px] text-muted pt-2">
        Send these traces to Langfuse, Grafana or any OpenTelemetry backend in
        <NuxtLink
          to="/settings/observability"
          class="underline"
        >Settings → Observability</NuxtLink>.
      </p>
    </div>
  </div>
</template>
