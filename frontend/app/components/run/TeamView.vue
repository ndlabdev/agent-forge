<script setup lang="ts">
import { useRunTreeQuery } from '~/queries/useRuns'

// The run's agent team, at the top of the page of any run in a tree of
// sub-agents (docs/features/multi-agent.md §5): A · Diagram (default),
// B · Timeline, or the plain List (also what a screen reader follows best).
const props = defineProps<{ runId: string, live?: boolean }>()

const { data } = useRunTreeQuery(() => props.runId, () => props.live ?? false)
const tree = computed(() => data.value?.data)
const show = computed(() => (tree.value?.node_count ?? 0) > 1)

type View = 'diagram' | 'timeline' | 'list'
const VIEWS: { value: View, label: string, icon: string }[] = [
  { value: 'diagram', label: 'Diagram', icon: 'i-lucide-network' },
  { value: 'timeline', label: 'Timeline', icon: 'i-lucide-chart-gantt' },
  { value: 'list', label: 'List', icon: 'i-lucide-list-tree' }
]
const KEY = 'run-team-view'
const view = ref<View>('diagram')
onMounted(() => {
  try {
    const saved = localStorage.getItem(KEY) as View | null
    if (saved && VIEWS.some(v => v.value === saved)) view.value = saved
  } catch { /* private mode: the default */ }
})
function pick(v: View) {
  view.value = v
  try {
    localStorage.setItem(KEY, v)
  } catch { /* not kept */ }
}
</script>

<template>
  <section
    v-if="show && tree"
    class="rounded-xl border border-default bg-default p-4 sm:p-6 space-y-4"
    aria-labelledby="run-team-title"
    data-testid="run-team"
  >
    <div class="flex flex-wrap items-center justify-between gap-3">
      <div class="flex items-center gap-2">
        <UIcon
          name="i-lucide-users"
          class="size-4 text-violet-500"
          aria-hidden="true"
        />
        <h2
          id="run-team-title"
          class="text-sm font-semibold"
        >
          Agent team
        </h2>
        <span class="text-xs text-muted tabular-nums">{{ tree.node_count }} runs · {{ tree.total_credits }} credits</span>
      </div>
      <UFieldGroup size="xs">
        <UButton
          v-for="v in VIEWS"
          :key="v.value"
          :icon="v.icon"
          :label="v.label"
          :color="view === v.value ? 'primary' : 'neutral'"
          :variant="view === v.value ? 'solid' : 'outline'"
          :aria-pressed="view === v.value"
          @click="pick(v.value)"
        />
      </UFieldGroup>
    </div>
    <RunTeamFlow
      v-if="view === 'diagram'"
      :tree="tree"
      :run-id="runId"
    />
    <RunTeamTimeline
      v-else-if="view === 'timeline'"
      :tree="tree"
      :run-id="runId"
    />
    <RunDelegationTree
      v-else
      :run-id="runId"
      :live="live"
      embedded
    />
  </section>
</template>
