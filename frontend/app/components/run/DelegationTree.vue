<script setup lang="ts">
import { useRunTreeQuery } from '~/queries/useRuns'
import type { RunStatus } from '~/types/run'
import type { BadgeColor } from '~/types/ui'

const props = defineProps<{ runId: string, live?: boolean }>()

const { data } = useRunTreeQuery(() => props.runId, () => props.live ?? false)

const tree = computed(() => data.value?.data)
// Only meaningful when there's an actual tree (root + ≥1 child): runs an agent
// delegated to, or the runs made by a multi-step agent's steps.
const nodes = computed(() => tree.value?.nodes ?? [])
const show = computed(() => (tree.value?.node_count ?? 0) > 1)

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
</script>

<template>
  <div
    v-if="show"
    class="rounded-xl border border-default bg-default p-5 sm:p-6 space-y-4"
  >
    <div class="flex items-center justify-between gap-3">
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
      <li
        v-for="node in nodes"
        :key="node.id"
        class="flex items-center gap-2 text-sm"
        :style="{ paddingLeft: `${node.depth * 20}px` }"
      >
        <UIcon
          v-if="node.depth > 0"
          name="i-lucide-corner-down-right"
          class="size-3.5 text-muted shrink-0"
          aria-hidden="true"
        />
        <UBadge
          :color="statusColor(node.status)"
          variant="subtle"
          size="sm"
        >
          {{ node.status }}
        </UBadge>
        <NuxtLink
          :to="`/runs/${node.id}`"
          class="font-medium truncate hover:underline"
          :class="{ 'text-primary': node.id !== props.runId }"
        >
          {{ node.agent_name ?? 'Unknown agent' }}
        </NuxtLink>
        <span class="text-xs text-muted tabular-nums ml-auto shrink-0">
          {{ node.credits_used }} cr · {{ node.total_tokens }} tok
        </span>
      </li>
    </ul>
  </div>
</template>
