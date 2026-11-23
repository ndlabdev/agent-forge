<script setup lang="ts">
import { useRunTreeQuery } from '~/queries/useRuns'
import type { RunSharedNote, RunStatus, RunTreeNode, RunTreeParallelGroup } from '~/types/run'
import type { BadgeColor } from '~/types/ui'
import { formatDuration, formatTimeAgo } from '~/utils/formatters'

// embedded: inside the Agent team card (its List view) — no card or title of its own.
const props = defineProps<{ runId: string, live?: boolean, embedded?: boolean }>()

const { data } = useRunTreeQuery(() => props.runId, () => props.live ?? false)

const tree = computed(() => data.value?.data)
// Only meaningful when there's an actual tree (root + ≥1 child): runs an agent
// delegated to, or the runs made by a multi-step agent's steps.
const nodes = computed(() => tree.value?.nodes ?? [])
const show = computed(() => (tree.value?.node_count ?? 0) > 1)
const notes = computed<RunSharedNote[]>(() => tree.value?.shared_notes ?? [])
const groups = computed(() => new Map((tree.value?.parallel_groups ?? []).map(g => [g.id, g])))

// The tree in order: each run under its parent; runs that ran at the same
// time (docs/features/multi-agent.md) under one "side by side" line.
type Row
  = | { kind: 'run', node: RunTreeNode, depth: number, grouped: boolean }
    | { kind: 'group', group: RunTreeParallelGroup, depth: number }
const rows = computed<Row[]>(() => {
  const byParent = new Map<string | null, RunTreeNode[]>()
  const ids = new Set(nodes.value.map(n => n.id))
  for (const n of nodes.value) {
    const parent = n.parent_run_id && ids.has(n.parent_run_id) ? n.parent_run_id : null
    byParent.set(parent, [...(byParent.get(parent) ?? []), n])
  }
  const startOf = (n: RunTreeNode) => n.started_at ?? n.created_at ?? ''
  const out: Row[] = []
  const walk = (parent: string | null, depth: number) => {
    const seen = new Set<string>()
    for (const n of [...(byParent.get(parent) ?? [])].sort((a, b) => startOf(a).localeCompare(startOf(b)))) {
      const group = n.parallel_group ? groups.value.get(n.parallel_group) : undefined
      if (group && !seen.has(group.id)) {
        seen.add(group.id)
        out.push({ kind: 'group', group, depth })
      }
      out.push({ kind: 'run', node: n, depth, grouped: !!group })
      walk(n.id, depth + 1)
    }
  }
  walk(null, 0)
  return out
})

const STATUS_COLOR: Record<RunStatus, BadgeColor> = {
  pending: 'neutral',
  running: 'info',
  waiting_approval: 'warning',
  success: 'success',
  error: 'error',
  timeout: 'warning',
  cancelled: 'neutral'
}

function statusColor(s: RunStatus): BadgeColor {
  return STATUS_COLOR[s] ?? 'neutral'
}

function groupLabel(g: RunTreeParallelGroup): string {
  const n = `${g.run_ids.length} runs`
  if (g.running) return `Running side by side · ${n}`
  return `Ran side by side · ${n} · ${formatDuration(g.wall_ms)}`
}

const expanded = ref(new Set<string>())
function toggle(key: string) {
  const next = new Set(expanded.value)
  if (next.has(key)) next.delete(key)
  else next.add(key)
  expanded.value = next
}
</script>

<template>
  <div
    v-if="show"
    :class="embedded ? 'space-y-4' : 'rounded-xl border border-default bg-default p-5 sm:p-6 space-y-4'"
    data-testid="run-tree"
  >
    <div
      v-if="!embedded"
      class="flex items-center justify-between gap-3"
    >
      <div class="flex items-center gap-2">
        <UIcon
          name="i-lucide-network"
          class="size-4 text-violet-500"
        />
        <p class="text-sm font-semibold">
          Run tree
        </p>
      </div>
      <p class="text-xs text-muted tabular-nums">
        {{ tree?.node_count }} runs · {{ tree?.total_credits }} credits
      </p>
    </div>

    <ul class="space-y-1">
      <template
        v-for="row in rows"
        :key="row.kind === 'run' ? row.node.id : `g-${row.group.id}`"
      >
        <li
          v-if="row.kind === 'group'"
          class="flex flex-wrap items-center gap-x-2 gap-y-0.5 pt-1 text-xs text-toned"
          :style="{ paddingLeft: `${row.depth * 20}px` }"
          data-testid="run-tree-group"
        >
          <UIcon
            name="i-lucide-columns-3"
            class="size-3.5 text-violet-500 shrink-0"
            aria-hidden="true"
          />
          <span class="font-medium">{{ groupLabel(row.group) }}</span>
          <span
            v-if="!row.group.running && row.group.sum_ms > row.group.wall_ms"
            class="text-muted"
          >({{ formatDuration(row.group.sum_ms) }} one after another)</span>
        </li>
        <li
          v-else
          class="flex items-center gap-2 text-sm"
          :style="{ paddingLeft: `${row.depth * 20}px` }"
        >
          <span
            class="flex min-w-0 flex-1 items-center gap-2"
            :class="row.grouped ? 'border-l-2 border-violet-400/60 pl-2' : ''"
          >
            <UIcon
              v-if="row.depth > 0 && !row.grouped"
              name="i-lucide-corner-down-right"
              class="size-3.5 text-muted shrink-0"
              aria-hidden="true"
            />
            <UBadge
              :color="statusColor(row.node.status)"
              variant="subtle"
              size="sm"
            >
              {{ row.node.status }}
            </UBadge>
            <NuxtLink
              :to="`/runs/${row.node.id}`"
              class="font-medium truncate hover:underline"
              :class="{ 'text-primary': row.node.id !== props.runId }"
            >
              {{ row.node.agent_name ?? 'Unknown agent' }}
            </NuxtLink>
            <span
              v-if="row.node.pipeline_step"
              class="text-xs text-muted shrink-0"
            >step {{ row.node.pipeline_step }}</span>
          </span>
          <span class="text-xs text-muted tabular-nums shrink-0">
            <template v-if="row.node.duration_ms">{{ formatDuration(row.node.duration_ms) }} · </template>{{ row.node.credits_used }} cr · {{ row.node.total_tokens }} tok
          </span>
        </li>
      </template>
    </ul>

    <section
      v-if="notes.length"
      class="space-y-2 border-t border-default pt-4"
      aria-labelledby="run-tree-notes"
      data-testid="run-tree-notes"
    >
      <div class="flex items-center gap-2">
        <UIcon
          name="i-lucide-sticky-note"
          class="size-4 text-violet-500"
          aria-hidden="true"
        />
        <h3
          id="run-tree-notes"
          class="text-sm font-semibold"
        >
          Shared notes
        </h3>
        <span class="text-xs text-muted">what these agents left each other</span>
      </div>
      <ul class="divide-y divide-default rounded-lg border border-default">
        <li
          v-for="note in notes"
          :key="note.key"
          class="space-y-1 p-3"
        >
          <div class="flex flex-wrap items-center gap-x-2 gap-y-0.5 text-xs">
            <code class="rounded bg-elevated px-1.5 py-0.5 font-mono text-highlighted">{{ note.key }}</code>
            <span class="text-muted">
              v{{ note.version }}<template v-if="note.written_by_agent"> · by {{ note.written_by_agent }}</template><template v-if="note.updated_at"> · {{ formatTimeAgo(note.updated_at) }}</template>
            </span>
          </div>
          <p
            class="whitespace-pre-wrap break-words text-sm text-toned"
            :class="{ 'line-clamp-4': !expanded.has(note.key) }"
          >
            {{ note.value }}
          </p>
          <button
            v-if="note.value.length > 280 || note.value.split('\n').length > 4"
            type="button"
            class="text-xs font-medium text-primary hover:underline"
            @click="toggle(note.key)"
          >
            {{ expanded.has(note.key) ? 'Show less' : 'Show all' }}
          </button>
          <p
            v-if="note.truncated && expanded.has(note.key)"
            class="text-xs text-muted"
          >
            The first 2,000 characters are shown.
          </p>
        </li>
      </ul>
    </section>
  </div>
</template>
