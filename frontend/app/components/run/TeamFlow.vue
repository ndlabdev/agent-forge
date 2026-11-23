<script setup lang="ts">
import type { RunTree } from '~/types/run'
import { TEAM_FLOW, shapeTree } from '~/utils/teamFlow'

// A · Run flow: the run as a diagram — who called whom, side by side, the
// task each got, the notes each left, and the answer (docs/features/multi-agent.md §5).
const props = defineProps<{ tree: RunTree, runId: string }>()

const shaped = computed(() => shapeTree(props.tree, props.runId))
const root = computed(() => shaped.value.root)
provide(TEAM_FLOW, {
  get runId() { return shaped.value.ctx.runId },
  childrenOf: id => shaped.value.ctx.childrenOf(id),
  notesOf: id => shaped.value.ctx.notesOf(id),
  group: id => shaped.value.ctx.group(id),
  at: iso => shaped.value.ctx.at(iso)
})
const kids = computed(() => root.value ? shaped.value.ctx.childrenOf(root.value.id) : [])
const rootNotes = computed(() => root.value ? shaped.value.ctx.notesOf(root.value.id) : [])
const anyRunning = computed(() => props.tree.nodes.some(n => ['pending', 'running', 'waiting_approval'].includes(n.status)))
const answerTo = computed(() => !root.value ? '' : root.value.id === props.runId ? { hash: '#result' } : `/runs/${root.value.id}#result`)
const answerState = computed(() => {
  const r = root.value
  if (!r) return ''
  if (r.status === 'success') return ''
  if (kids.value.some(k => ['pending', 'running'].includes(k.status))) return 'Waiting for its sub-agents…'
  if (['pending', 'running'].includes(r.status)) return 'Reading the results and writing the answer…'
  return r.status === 'timeout' ? 'Ran out of time before answering.' : 'Ended without an answer.'
})
</script>

<template>
  <div
    v-if="root"
    class="flex flex-col items-center"
    data-testid="team-flow"
  >
    <div class="w-full max-w-sm">
      <RunTeamCard
        :node="root"
        :role="kids.length ? 'coordinator' : 'run'"
        :current="root.id === runId"
      />
    </div>
    <p
      v-if="tree.deadline_seconds"
      class="mt-2 rounded-full border border-default bg-default px-3 py-1 text-xs text-toned"
    >
      Deadline {{ tree.deadline_seconds }} s · sub-agents by {{ tree.deadline_seconds - (tree.fan_in_reserve_seconds ?? 0) }} s
    </p>
    <template v-if="kids.length">
      <div
        class="team-stem"
        aria-hidden="true"
      />
      <div class="w-full">
        <RunTeamLevel
          :parent-id="root.id"
          :depth="1"
        />
      </div>
      <div
        class="team-stem"
        aria-hidden="true"
      />
      <p class="mb-2 text-xs text-muted">
        Fan-in: results back in the order asked
      </p>
      <div
        class="w-full max-w-md rounded-xl border-2 border-violet-500 bg-default p-3 text-center"
        data-testid="team-answer"
      >
        <p class="text-sm font-semibold">
          Answer · {{ root.agent_name ?? 'coordinator' }}
        </p>
        <p
          v-if="root.result"
          class="mt-1 line-clamp-3 text-sm text-toned"
        >
          {{ root.result }}
        </p>
        <p
          v-else
          class="mt-1 text-sm text-toned"
          :class="{ 'animate-pulse': anyRunning }"
        >
          {{ answerState }}
        </p>
        <ULink
          v-if="root.result"
          :to="answerTo"
          class="mt-2 inline-block text-xs font-medium text-primary"
        >
          Read the answer
        </ULink>
      </div>
    </template>
    <div
      v-if="rootNotes.length"
      class="mt-3 grid w-full max-w-md gap-2"
    >
      <RunTeamNote
        v-for="note in rootNotes"
        :key="note.key"
        :note="note"
        :at="shaped.ctx.at(note.updated_at)"
      />
    </div>
  </div>
</template>

<style scoped>
.team-stem {
  height: 1.25rem;
  border-left: 2px solid var(--ui-border-accented);
}
</style>
