<script setup lang="ts">
import type { RunTreeNode } from '~/types/run'
import { formatDuration } from '~/utils/formatters'
import { TEAM_FLOW, type TeamFlowContext } from '~/utils/teamFlow'

// The runs one run made, in one group under it — and theirs under them
// (recursive; a tree is at most 2 levels of sub-agents deep). The group's
// box says how they ran (side by side, or one after another); one line comes
// into it from the run above, so no line crosses its border.
const props = defineProps<{ parentId: string, depth: number }>()

const ctx = inject(TEAM_FLOW) as TeamFlowContext
const kids = computed<RunTreeNode[]>(() => ctx.childrenOf(props.parentId))
const group = computed(() => {
  const ids = new Set(kids.value.map(k => k.parallel_group).filter(Boolean))
  return ids.size === 1 && kids.value.every(k => k.parallel_group) ? ctx.group([...ids][0]!) : null
})

function roleOf(n: RunTreeNode): string {
  if (n.pipeline_step) return `step ${n.pipeline_step}`
  return ctx.childrenOf(n.id).length ? 'sub-agent · coordinates' : 'sub-agent'
}
</script>

<template>
  <div
    class="rounded-2xl border p-3 sm:p-4"
    :class="group
      ? 'border-violet-200 bg-violet-50/80 dark:border-violet-800/60 dark:bg-violet-950/30'
      : kids.length > 1 ? 'border-dashed border-default bg-elevated/40' : 'border-transparent p-0 sm:p-0'"
  >
    <p
      v-if="group"
      class="mb-3 flex flex-wrap items-center justify-center gap-x-1.5 text-center text-xs text-violet-800 dark:text-violet-200"
      data-testid="team-side-by-side"
    >
      <UIcon
        name="i-lucide-columns-3"
        class="size-3.5"
        aria-hidden="true"
      />
      <span class="font-semibold">{{ group.running ? 'Running side by side' : 'Ran side by side' }} · {{ group.run_ids.length }} runs<template v-if="!group.running"> · {{ formatDuration(group.wall_ms) }}</template></span>
      <span
        v-if="!group.running && group.sum_ms > group.wall_ms"
        class="text-toned"
      >({{ formatDuration(group.sum_ms) }} one after another)</span>
    </p>
    <p
      v-else-if="kids.length > 1"
      class="mb-3 text-center text-xs text-toned"
    >
      One after another · {{ kids.length }} runs
    </p>
    <ul
      class="grid gap-3 sm:gap-4"
      :class="kids.length > 1 ? 'grid-cols-[repeat(auto-fit,minmax(min(100%,14rem),1fr))]' : 'mx-auto max-w-sm'"
      role="list"
    >
      <li
        v-for="kid in kids"
        :key="kid.id"
        class="flex min-w-0 flex-col"
      >
        <div class="relative z-10">
          <RunTeamCard
            :node="kid"
            :role="roleOf(kid)"
            :current="kid.id === ctx.runId"
            show-task
          />
        </div>
        <!-- Its notes, tucked under its card: they are what it left the others. -->
        <RunTeamNote
          v-for="note in ctx.notesOf(kid.id)"
          :key="note.key"
          :note="note"
          :at="ctx.at(note.updated_at)"
          attached
        />
        <template v-if="depth < 3 && ctx.childrenOf(kid.id).length">
          <div
            class="mx-auto h-4 border-l-2 border-[var(--ui-border-accented)]"
            aria-hidden="true"
          />
          <RunTeamLevel
            :parent-id="kid.id"
            :depth="depth + 1"
          />
        </template>
      </li>
    </ul>
  </div>
</template>
