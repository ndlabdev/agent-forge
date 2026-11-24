<script setup lang="ts">
import type { RunOut } from '~/types/run'
import { useRunsQuery } from '~/queries/useRuns'
import { useQuery } from '@tanstack/vue-query'
import type { ApiResponse } from '~/types/api'
import { nothingFound } from '~/utils/listRows'

// What Run on a list is, in a picture (direction B3) — shown until the agent
// has run one: your list → the agent, once per row → your table back. Its rows
// are tasks this agent answered before (the viewer's own runs), so it is about
// this agent and costs nothing to show; "Try it" puts them in the form — it
// doesn't run anything.
const props = defineProps<{
  agentId: string
  agentName: string
}>()

const emit = defineEmits<{
  upload: []
  paste: []
  example: [rows: string[]]
}>()

const { data, isLoading } = useRunsQuery(computed(() => ({ agent: props.agentId, status: 'success' as const })))

const oneLine = (text: string) => text.replace(/\s+/g, ' ').trim()

function answerOf(run: RunOut): string {
  const output = run.output
  if (output && typeof output === 'object' && !Array.isArray(output)) {
    return Object.values(output as Record<string, unknown>)
      .filter(v => v !== null && v !== undefined && v !== '')
      .map(v => typeof v === 'string' ? v : JSON.stringify(v)).join(' · ')
  }
  return (run.result ?? '').replace(/[#*_`>|]/g, '')
}

// Different tasks it was given here. (The list has no answers: those are read
// from the runs themselves, a few of them.)
const candidates = computed(() => {
  const seen = new Set<string>()
  const ids: string[] = []
  for (const run of data.value?.pages.flatMap(p => p.data) ?? []) {
    const task = oneLine(run.task)
    if (run.source !== 'manual' || !task || task.length > 300 || seen.has(task.toLowerCase())) continue
    seen.add(task.toLowerCase())
    ids.push(run.id)
    if (ids.length === 6) break
  }
  return ids
})
const { api } = useApi()
const { data: answered, isFetching } = useQuery({
  queryKey: computed(() => ['batch-intro-examples', props.agentId, ...candidates.value]),
  queryFn: () => Promise.all(candidates.value.map(id =>
    api<ApiResponse<RunOut>>(`/runs/${id}`).then(r => r.data).catch(() => null))),
  enabled: computed(() => candidates.value.length >= 2),
  staleTime: 60_000
})

/** Up to three of them it answered. */
const examples = computed(() => {
  const found = (answered.value ?? [])
    .filter((run): run is RunOut => !!run && !nothingFound(run.result, run.output))
    .slice(0, 3)
    .map(run => ({ task: oneLine(run.task), answer: oneLine(answerOf(run)).slice(0, 160) }))
  return found.length >= 2 ? found : []
})

const shown = computed(() => examples.value.length
  ? examples.value
  : [1, 2, 3].map(n => ({ task: `Row ${n} of your list`, answer: `Its answer to row ${n}` })))
</script>

<template>
  <section
    class="rounded-xl border border-default bg-default p-5 sm:p-7"
    aria-labelledby="list-intro-title"
    data-testid="batch-intro"
  >
    <h3
      id="list-intro-title"
      class="text-base font-semibold"
    >
      Run {{ agentName }} on a whole list
    </h3>
    <p class="mt-1 text-sm text-muted">
      Same job, many inputs: give it a list, and it answers every row — you get a table back.
    </p>

    <USkeleton
      v-if="isLoading || isFetching"
      class="mt-6 h-40 rounded-xl"
    />
    <div
      v-else
      class="mt-6 flex flex-col items-stretch lg:flex-row lg:items-center"
    >
      <div class="min-w-0 space-y-1.5 lg:flex-1">
        <p class="text-xs font-medium text-muted">
          Your list
        </p>
        <p
          v-for="row in shown"
          :key="row.task"
          class="truncate rounded-lg border border-default bg-elevated/40 px-3 py-2 text-xs"
          :title="row.task"
        >
          {{ row.task }}
        </p>
      </div>
      <span
        class="lane"
        aria-hidden="true"
      ><i /></span>
      <div class="shrink-0 rounded-xl border-2 border-primary px-4 py-3 text-center lg:max-w-44">
        <p class="text-sm font-semibold wrap-anywhere">
          {{ agentName }}
        </p>
        <p class="text-xs text-muted">
          once per row
        </p>
      </div>
      <span
        class="lane"
        aria-hidden="true"
      ><i class="[animation-delay:1.2s]" /></span>
      <div class="min-w-0 space-y-1.5 lg:flex-1">
        <p class="text-xs font-medium text-muted">
          Your table back
        </p>
        <p
          v-for="row in shown"
          :key="row.answer"
          class="truncate rounded-lg border border-success/30 bg-success/5 px-3 py-2 text-xs"
          :title="row.answer"
        >
          {{ row.answer }}
        </p>
      </div>
    </div>

    <div class="mt-6 flex flex-wrap gap-2">
      <UButton
        icon="i-lucide-upload"
        @click="emit('upload')"
      >
        Upload a spreadsheet
      </UButton>
      <UButton
        icon="i-lucide-clipboard-paste"
        color="neutral"
        variant="outline"
        @click="emit('paste')"
      >
        Paste a list
      </UButton>
      <UButton
        v-if="examples.length"
        color="neutral"
        variant="ghost"
        icon="i-lucide-flask-conical"
        data-testid="batch-example"
        @click="emit('example', examples.map(e => e.task))"
      >
        Try it with {{ examples.length }} example rows
      </UButton>
    </div>
    <p
      v-if="examples.length"
      class="mt-2 text-xs text-muted"
    >
      The examples are tasks you gave this agent before. Nothing runs until you say so.
    </p>
  </section>
</template>

<style scoped>
/* A link with a dot running along it: down on a phone, across on a wide screen. */
.lane {
  position: relative;
  align-self: center;
  flex: none;
  width: 2px;
  height: 1.75rem;
  margin-block: 0.375rem;
  background: var(--ui-border-accented);
}
.lane i {
  position: absolute;
  left: -3px;
  width: 8px;
  height: 8px;
  border-radius: 9999px;
  background: var(--ui-primary);
  animation: lane-down 2.4s linear infinite;
}
@media (min-width: 1024px) {
  .lane { width: 2.5rem; height: 2px; margin: 1.25rem 0.5rem 0; }
  .lane i { top: -3px; left: auto; animation-name: lane-across; }
}
@keyframes lane-down { 0% { top: 0; opacity: 0; } 15%, 85% { opacity: 1; } 100% { top: calc(100% - 8px); opacity: 0; } }
@keyframes lane-across { 0% { left: 0; opacity: 0; } 15%, 85% { opacity: 1; } 100% { left: calc(100% - 8px); opacity: 0; } }
@media (prefers-reduced-motion: reduce) {
  .lane i { display: none; }
}
</style>
