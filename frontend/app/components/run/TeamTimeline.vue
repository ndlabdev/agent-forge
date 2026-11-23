<script setup lang="ts">
import type { RunStatus, RunTree, RunTreeNode } from '~/types/run'
import { inOrder, shapeTree, ticks } from '~/utils/teamFlow'

// B · Timeline: every run of the tree on one time axis — who ran side by
// side, where the coordinator waited, when notes were left, and the run
// against its deadline (docs/features/multi-agent.md §5).
const props = defineProps<{ tree: RunTree, runId: string }>()

const now = useNow({ interval: 1000 })
const shaped = computed(() => shapeTree(props.tree, props.runId))
const rows = computed(() => inOrder(shaped.value.root, shaped.value.ctx))
const t0 = computed(() => {
  const root = shaped.value.root
  return root?.started_at ? Date.parse(root.started_at) : null
})
const ACTIVE: RunStatus[] = ['pending', 'running', 'waiting_approval']

function span(n: RunTreeNode): [number, number] | null {
  if (t0.value == null || !n.started_at) return null
  const start = (Date.parse(n.started_at) - t0.value) / 1000
  const end = n.completed_at
    ? (Date.parse(n.completed_at) - t0.value) / 1000
    : ACTIVE.includes(n.status) ? (now.value.getTime() - t0.value) / 1000 : start
  return [Math.max(0, start), Math.max(start, end)]
}

const max = computed(() => Math.max(0.001, ...rows.value.map(r => span(r.node)?.[1] ?? 0)) * 1.04)
const axis = computed(() => ticks(max.value).filter(t => t <= max.value))
const pct = (s: number) => `${(s / max.value) * 100}%`
const width = (a: number, b: number) => `${(Math.max(b - a, 0) / max.value) * 100}%`

// The coordinator's bar: working, waiting for its sub-agents, then reading
// their results and answering.
const rootPhases = computed(() => {
  const root = shaped.value.root
  const s = root && span(root)
  const kids = root ? shaped.value.ctx.childrenOf(root.id).map(span).filter(Boolean) as [number, number][] : []
  if (!s || !kids.length) return null
  const first = Math.min(...kids.map(k => k[0]))
  const last = Math.max(...kids.map(k => k[1]))
  return [
    { from: s[0], to: Math.min(first, s[1]), kind: 'work', label: 'plans, calls' },
    { from: first, to: Math.min(last, s[1]), kind: 'wait', label: 'waits for sub-agents' },
    { from: last, to: s[1], kind: 'work', label: 'answers' }
  ].filter(p => p.to - p.from > 0.0005)
})

function seconds(v: number): string {
  return v < 10 ? `${v.toFixed(1)} s` : `${Math.round(v)} s`
}

const BAR: Record<string, string> = {
  success: 'bg-emerald-700 text-white',
  error: 'bg-red-700 text-white',
  timeout: 'bg-amber-600 text-white',
  cancelled: 'bg-slate-500 text-white',
  running: 'bg-sky-700 text-white animate-pulse',
  pending: 'bg-slate-400 text-white',
  waiting_approval: 'bg-amber-500 text-white'
}

const deadline = computed(() => props.tree.deadline_seconds ?? null)
const reserve = computed(() => props.tree.fan_in_reserve_seconds ?? 0)
const used = computed(() => {
  const root = shaped.value.root
  return root ? span(root)?.[1] ?? 0 : 0
})
</script>

<template>
  <div
    class="space-y-5"
    data-testid="team-timeline"
  >
    <div class="flex flex-wrap gap-x-4 gap-y-1 text-xs text-toned">
      <span class="inline-flex items-center gap-1.5"><span class="h-2.5 w-3.5 rounded-sm bg-violet-600" />coordinator working</span>
      <span class="inline-flex items-center gap-1.5"><span class="h-2.5 w-3.5 rounded-sm border border-violet-300 bg-violet-100 dark:bg-violet-900/40" />coordinator waiting</span>
      <span class="inline-flex items-center gap-1.5"><span class="h-2.5 w-3.5 rounded-sm bg-emerald-700" />sub-agent</span>
      <span class="inline-flex items-center gap-1.5"><span class="size-2.5 rounded-full bg-amber-300" />shared note written</span>
    </div>

    <div class="overflow-x-auto">
      <div class="min-w-[36rem]">
        <ul
          class="space-y-2"
          role="list"
        >
          <li
            v-for="{ node, depth } in rows"
            :key="node.id"
            class="grid grid-cols-[minmax(8rem,13rem)_1fr] items-center gap-3"
          >
            <NuxtLink
              :to="node.id === runId ? undefined : `/runs/${node.id}`"
              class="truncate text-sm"
              :class="[depth ? 'pl-4 text-default' : 'font-semibold', node.id === runId ? '' : 'hover:underline']"
              :style="{ paddingLeft: depth > 1 ? `${depth}rem` : undefined }"
              :title="node.agent_name ?? undefined"
            >{{ node.agent_name ?? 'Unknown agent' }}</NuxtLink>
            <div class="relative h-8 rounded bg-elevated/60">
              <template v-if="span(node)">
                <template v-if="depth === 0 && rootPhases">
                  <div
                    v-for="(p, i) in rootPhases"
                    :key="i"
                    class="absolute top-0 flex h-8 items-center overflow-hidden whitespace-nowrap px-2 text-xs"
                    :class="p.kind === 'work' ? 'bg-violet-600 text-white' : 'border border-violet-300 bg-violet-100 text-violet-900 dark:bg-violet-900/40 dark:text-violet-100'"
                    :style="{ left: pct(p.from), width: width(p.from, p.to) }"
                    :aria-label="`${node.agent_name}: ${p.label}, ${seconds(p.from)} to ${seconds(p.to)}`"
                    :title="`${p.label} · ${seconds(p.to - p.from)}`"
                    role="img"
                  >
                    <!-- Too narrow for words: the title and the label carry them. -->
                    <template v-if="(p.to - p.from) / max > 0.2">
                      {{ p.label }} · {{ seconds(p.to - p.from) }}
                    </template>
                  </div>
                </template>
                <div
                  v-else
                  class="absolute top-0 flex h-8 items-center justify-end overflow-hidden rounded px-2 text-xs font-semibold"
                  :class="BAR[node.status] ?? 'bg-slate-500 text-white'"
                  :style="{ left: pct(span(node)![0]), width: width(span(node)![0], span(node)![1]) }"
                  role="img"
                  :aria-label="`${node.agent_name}: ${node.status}, ${seconds(span(node)![0])} to ${seconds(span(node)![1])}`"
                >
                  {{ seconds(span(node)![1] - span(node)![0]) }}
                </div>
                <span
                  v-for="note in shaped.ctx.notesOf(node.id)"
                  :key="note.key"
                  class="absolute top-1/2 size-3 -translate-x-1/2 -translate-y-1/2 rounded-full border-2 border-white bg-amber-300"
                  :style="{ left: pct(shaped.ctx.at(note.updated_at) ?? 0) }"
                  :title="`${note.key} written at +${(shaped.ctx.at(note.updated_at) ?? 0).toFixed(2)} s`"
                  role="img"
                  :aria-label="`Note ${note.key} written at ${(shaped.ctx.at(note.updated_at) ?? 0).toFixed(2)} seconds`"
                />
              </template>
              <span
                v-else
                class="flex h-8 items-center px-2 text-xs text-muted"
              >not started</span>
            </div>
          </li>
        </ul>
        <div
          class="mt-1 grid grid-cols-[minmax(8rem,13rem)_1fr] gap-3"
          aria-hidden="true"
        >
          <span />
          <div class="relative h-5">
            <span
              v-for="t in axis"
              :key="t"
              class="absolute -translate-x-1/2 text-xs tabular-nums text-muted"
              :style="{ left: pct(t) }"
            >{{ seconds(t) }}</span>
          </div>
        </div>
      </div>
    </div>

    <div
      v-if="deadline"
      class="space-y-2 border-t border-default pt-4"
      data-testid="team-deadline"
    >
      <p class="text-sm font-semibold">
        Against its deadline
      </p>
      <div
        class="relative h-3 rounded-full bg-elevated"
        role="img"
        :aria-label="`This run used ${seconds(used)} of its ${deadline} s; sub-agents must end by ${deadline - reserve} s`"
      >
        <div
          class="absolute inset-y-0 rounded-r-full bg-violet-200 dark:bg-violet-900/60"
          :style="{ left: `${((deadline - reserve) / deadline) * 100}%`, right: '0' }"
        />
        <div
          class="absolute inset-y-0 left-0 rounded-l-full bg-violet-600"
          :style="{ width: `max(6px, ${Math.min(used / deadline, 1) * 100}%)` }"
        />
      </div>
      <div class="flex flex-wrap justify-between gap-2 text-xs text-toned">
        <span>this run: {{ seconds(used) }} ({{ ((used / deadline) * 100).toFixed(1) }}% of its time)</span>
        <span>sub-agents end by {{ deadline - reserve }} s · {{ reserve }} s kept to answer · <b class="text-error">deadline {{ deadline }} s</b></span>
      </div>
    </div>
  </div>
</template>
