<script setup lang="ts">
import { useTeamMapQuery } from '~/queries/useAgents'
import { getErrorMessage } from '~/utils/error'

// C · Team map (Agents page): how the agents in view fit together — which
// may call which (decided at run time, dashed) and which run fixed steps
// (solid). docs/features/multi-agent.md §5.
const emit = defineEmits<{ list: [] }>()

const { data, isLoading, isError, error, refetch } = useTeamMapQuery()
const map = computed(() => data.value?.data)

type Show = 'all' | 'delegates' | 'multi' | 'single'
const show = ref<Show>('all')
const chips = computed(() => {
  const c = map.value?.counts
  if (!c) return []
  return [
    { value: 'all' as const, label: `All agents · ${c.total}` },
    { value: 'delegates' as const, label: `Delegates · ${c.delegates}` },
    { value: 'multi' as const, label: `Multi-step · ${c.multi_step}` },
    { value: 'single' as const, label: `Single · ${c.single}` }
  ]
})
const see = (part: Show) => show.value === 'all' || show.value === part

// Agents with the same steps, named in a line: the first three, then a count.
function namesOf(agents: { name: string }[]): string {
  const shown = agents.slice(0, 3).map(a => a.name).join(', ')
  return agents.length > 3 ? `${shown} and ${agents.length - 3} more` : shown
}
const FIRST_CHAINS = 6
const allChains = ref(false)
const chains = computed(() => {
  const list = map.value?.multi_step ?? []
  return allChains.value || show.value === 'multi' ? list : list.slice(0, FIRST_CHAINS)
})
</script>

<template>
  <div
    class="space-y-5"
    data-testid="team-map"
  >
    <USkeleton
      v-if="isLoading"
      class="h-64 rounded-2xl"
    />
    <UAlert
      v-else-if="isError"
      color="error"
      variant="subtle"
      icon="i-lucide-circle-x"
      title="Couldn't load the team map"
      :description="getErrorMessage(error, '')"
      :actions="[{ label: 'Try again', color: 'neutral', variant: 'outline', onClick: () => { refetch() } }]"
    />
    <template v-else-if="map">
      <div
        class="flex flex-wrap gap-2"
        role="group"
        aria-label="Show"
      >
        <UButton
          v-for="c in chips"
          :key="c.value"
          size="sm"
          :label="c.label"
          :color="show === c.value ? 'neutral' : 'neutral'"
          :variant="show === c.value ? 'solid' : 'outline'"
          :aria-pressed="show === c.value"
          class="rounded-full"
          @click="show = c.value"
        />
      </div>

      <UEmpty
        v-if="!map.delegates.length && !map.multi_step.length && show !== 'single'"
        icon="i-lucide-users"
        title="Your agents all work alone"
        description="Let an agent call others (its Collaboration settings) or give one steps, and the team shows here."
      />

      <div class="space-y-5">
        <section
          v-if="see('delegates') && map.delegates.length"
          class="space-y-4 rounded-2xl border border-violet-200 bg-violet-50/70 p-4 dark:border-violet-800/60 dark:bg-violet-950/30"
          aria-labelledby="team-delegates"
          data-testid="team-map-delegates"
        >
          <div>
            <h3
              id="team-delegates"
              class="text-sm font-semibold text-violet-800 dark:text-violet-200"
            >
              Delegates
            </h3>
            <p class="text-xs text-toned">
              The coordinator decides at run time whom to call — side by side, at most 3 sub-agent runs per task.
            </p>
          </div>
          <div class="grid gap-4 [grid-template-columns:repeat(auto-fit,minmax(min(100%,28rem),1fr))]">
            <div
              v-for="d in map.delegates"
              :key="d.id"
              class="rounded-xl border border-violet-100 bg-default/70 p-4 dark:border-violet-900/50"
              data-testid="team-map-tree"
            >
              <NuxtLink
                :to="`/agents/${d.id}`"
                class="mx-auto block w-full max-w-xs rounded-xl border-2 border-violet-500 bg-default px-3 py-2 text-center text-sm font-semibold hover:bg-elevated"
              >
                {{ d.name }}
                <span class="block text-xs font-normal text-toned">may call {{ d.collaborators.length }}</span>
              </NuxtLink>
              <ul
                class="tree-kids"
                :style="{ '--n': d.collaborators.length }"
                role="list"
                :aria-label="`${d.name} may call`"
              >
                <li
                  v-for="c in d.collaborators"
                  :key="c.id"
                  class="tree-kid"
                >
                  <NuxtLink
                    :to="`/agents/${c.id}`"
                    class="flex h-full min-h-11 items-center justify-center rounded-xl border border-default bg-default px-3 py-2 text-center text-sm font-semibold leading-5 hover:bg-elevated"
                  >{{ c.name }}</NuxtLink>
                </li>
              </ul>
            </div>
          </div>
        </section>

        <section
          v-if="see('multi') && map.multi_step.length"
          class="space-y-4 rounded-2xl border border-sky-200 bg-sky-50/70 p-4 dark:border-sky-800/60 dark:bg-sky-950/30"
          aria-labelledby="team-multi"
          data-testid="team-map-multi"
        >
          <div>
            <h3
              id="team-multi"
              class="text-sm font-semibold text-sky-800 dark:text-sky-200"
            >
              Multi-step
            </h3>
            <p class="text-xs text-toned">
              Always in this order; each step is a run of that agent.
            </p>
          </div>
          <div class="grid gap-3 md:grid-cols-2">
            <div
              v-for="(chain, i) in chains"
              :key="i"
              class="space-y-2 rounded-xl border border-sky-200 bg-default p-3 dark:border-sky-800/60"
            >
              <p class="text-xs text-toned">
                <b class="text-default">{{ namesOf(chain.agents) }}</b>
                · {{ chain.agents.length }} agent{{ chain.agents.length === 1 ? '' : 's' }} with these steps
              </p>
              <ol
                class="flex flex-wrap items-center gap-1.5"
                :aria-label="`Steps of ${chain.agents[0]?.name}`"
              >
                <li
                  v-for="(step, k) in chain.steps"
                  :key="k"
                  class="flex items-center gap-1.5"
                >
                  <span
                    v-if="step.type === 'approval'"
                    class="rounded-lg border border-dashed border-sky-400 px-2 py-1 text-xs text-toned"
                  >a person approves</span>
                  <span
                    v-else
                    class="flex flex-col gap-1"
                  >
                    <NuxtLink
                      v-for="a in step.agents"
                      :key="a.id"
                      :to="`/agents/${a.id}`"
                      class="rounded-lg border border-sky-300 px-2 py-1 text-xs font-medium leading-4 hover:bg-elevated dark:border-sky-700"
                      :title="step.type === 'parallel' ? `Step ${step.step_number}, in parallel` : `Step ${step.step_number}`"
                    >{{ a.name }}</NuxtLink>
                  </span>
                  <UIcon
                    v-if="k < chain.steps.length - 1"
                    name="i-lucide-arrow-right"
                    class="size-3.5 shrink-0 text-sky-700 dark:text-sky-300"
                    aria-hidden="true"
                  />
                </li>
              </ol>
            </div>
          </div>
          <UButton
            v-if="show === 'all' && map.multi_step.length > FIRST_CHAINS"
            size="sm"
            color="neutral"
            variant="outline"
            :label="allChains ? 'Show fewer' : `Show all ${map.multi_step.length} step orders (${map.counts.multi_step} agents)`"
            @click="allChains = !allChains"
          />
        </section>
      </div>

      <div
        v-if="see('single')"
        class="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-default bg-default px-4 py-3 text-sm"
      >
        <span><b>{{ map.counts.single }} single agent{{ map.counts.single === 1 ? '' : 's' }}</b> — no sub-agents, no steps.</span>
        <UButton
          size="sm"
          color="neutral"
          variant="outline"
          label="See them in the list"
          @click="emit('list')"
        />
      </div>
    </template>
  </div>
</template>

<style scoped>
/* "May call": one dashed tree per coordinator. Each line is one element (no
   pieces overlapping at the joins): the stem, one bar across the children's
   centres, one stub down to each child. On a phone: a trunk down the left. */
.tree-kids {
  --c: rgb(124 58 237);
  --gap: 0.75rem;
  position: relative;
  display: grid;
  grid-template-columns: repeat(var(--n), minmax(0, 1fr));
  gap: var(--gap);
  max-width: calc(var(--n) * 12rem + (var(--n) - 1) * var(--gap));
  margin: 0 auto;
  padding: 2rem 0 0;
  list-style: none;
}
.tree-kids::before, .tree-kids::after, .tree-kid::before, .tree-kid::after { content: ""; position: absolute; }
.tree-kids::before, .tree-kid::before { width: 2px; background: repeating-linear-gradient(to bottom, var(--c) 0 6px, transparent 6px 10px); }
.tree-kids::after, .tree-kid::after { height: 2px; background: repeating-linear-gradient(to right, var(--c) 0 6px, transparent 6px 10px); }
/* the stem from the coordinator, the bar from the first child's centre to the last's */
.tree-kids::before { top: 0; left: calc(50% - 1px); height: 1rem; }
.tree-kids::after { top: 1rem; left: calc((100% - (var(--n) - 1) * var(--gap)) / var(--n) / 2); right: calc((100% - (var(--n) - 1) * var(--gap)) / var(--n) / 2); }
.tree-kid { position: relative; min-width: 0; }
.tree-kid::before { top: -1rem; left: calc(50% - 1px); height: 1rem; }
.tree-kid::after { display: none; }

@media (max-width: 639px) {
  .tree-kids { grid-template-columns: 1fr; max-width: none; padding: 0.75rem 0 0 1.75rem; }
  .tree-kids::before, .tree-kids::after { display: none; }
  /* the trunk, child by child — each piece from the gap above it to the next
     (the last to its own middle) — and a branch to each */
  .tree-kid::before { top: calc(-1 * var(--gap)); left: calc(-1rem - 1px); height: calc(100% + var(--gap)); }
  .tree-kid:first-child::before { top: -0.75rem; height: calc(100% + 0.75rem); }
  .tree-kid:last-child::before { height: calc(50% + var(--gap)); }
  .tree-kid:first-child:last-child::before { height: calc(50% + 0.75rem); }
  .tree-kid::after { display: block; top: calc(50% - 1px); left: -1rem; width: 1rem; }
}
</style>
