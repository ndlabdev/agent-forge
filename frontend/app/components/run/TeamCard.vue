<script setup lang="ts">
import type { RunTreeNode } from '~/types/run'
import { formatDuration } from '~/utils/formatters'

// One run on the team diagram (docs/features/multi-agent.md §5).
const props = defineProps<{
  node: RunTreeNode
  /** What it is in the tree: "coordinator", "sub-agent", "step 2". */
  role: string
  /** The run whose page this is. */
  current?: boolean
  /** Show the task it was given (a sub-agent's card). */
  showTask?: boolean
}>()

const active = computed(() => ['pending', 'running', 'waiting_approval'].includes(props.node.status))
</script>

<template>
  <article
    class="team-card relative w-full rounded-xl border bg-default p-3 text-left shadow-xs"
    :class="current ? 'border-violet-500 ring-2 ring-violet-500/25' : 'border-default'"
    :aria-label="`${node.agent_name ?? 'Unknown agent'}, ${role}, ${node.status}`"
    data-testid="team-card"
  >
    <div class="flex items-center justify-between gap-2">
      <span class="relative flex items-center">
        <RunStatusBadge :status="node.status" />
        <span
          v-if="active"
          class="absolute -right-1 -top-1 size-2 rounded-full bg-info animate-pulse"
          aria-hidden="true"
        />
      </span>
      <span class="text-xs tabular-nums text-muted">{{ node.duration_ms ? formatDuration(node.duration_ms) : active ? 'running…' : '' }}</span>
    </div>
    <p class="mt-2 text-sm font-semibold leading-5">
      <NuxtLink
        v-if="!current"
        :to="`/runs/${node.id}`"
        class="hover:underline after:absolute after:inset-0 after:rounded-xl focus-visible:outline-none focus-visible:after:outline-2 focus-visible:after:outline-primary"
      >{{ node.agent_name ?? 'Unknown agent' }}</NuxtLink>
      <span v-else>{{ node.agent_name ?? 'Unknown agent' }}</span>
    </p>
    <p class="text-xs text-toned">
      {{ role }}<template v-if="current">
        · this run
      </template>
    </p>
    <p
      v-if="showTask && node.task"
      class="mt-1.5 line-clamp-2 text-xs leading-4 text-toned"
      :title="node.task"
    >
      “{{ node.task }}”
    </p>
    <p class="mt-1.5 text-xs tabular-nums text-muted">
      {{ node.credits_used }} cr · {{ node.total_tokens.toLocaleString() }} tok
    </p>
  </article>
</template>
