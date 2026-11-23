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
          <div class="grid gap-6 md:grid-cols-2 xl:grid-cols-3">
            <div
              v-for="d in map.delegates"
              :key="d.id"
              class="flex flex-col items-center"
            >
              <NuxtLink
                :to="`/agents/${d.id}`"
                class="w-full max-w-xs rounded-xl border-2 border-violet-500 bg-default px-3 py-2 text-center text-sm font-semibold hover:bg-elevated"
              >
                {{ d.name }}
                <span class="block text-xs font-normal text-toned">may call {{ d.collaborators.length }}</span>
              </NuxtLink>
              <div
                class="map-stem map-stem--dashed"
                aria-hidden="true"
              />
              <ul
                class="map-row map-row--dashed w-full"
                role="list"
                :aria-label="`${d.name} may call`"
              >
                <li
                  v-for="c in d.collaborators"
                  :key="c.id"
                  class="map-branch"
                  :class="{ 'map-branch--only': d.collaborators.length === 1 }"
                >
                  <NuxtLink
                    :to="`/agents/${c.id}`"
                    class="block rounded-xl border border-default bg-default px-2 py-2 text-center text-xs font-semibold leading-4 hover:bg-elevated"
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
.map-stem { height: 1rem; border-left: 2px dashed rgb(124 58 237); }
.map-row { display: flex; justify-content: center; gap: 0.75rem; margin: 0; padding: 1rem 0 0; list-style: none; }
.map-branch { position: relative; flex: 1 1 0; min-width: 0; max-width: 11rem; }
.map-branch::before { content: ""; position: absolute; top: -1rem; left: 50%; height: 1rem; border-left: 2px dashed rgb(124 58 237); }
.map-branch::after { content: ""; position: absolute; top: -1rem; left: -0.375rem; right: -0.375rem; border-top: 2px dashed rgb(124 58 237); }
.map-branch:first-child::after { left: 50%; }
.map-branch:last-child::after { right: 50%; }
.map-branch--only::after { display: none; }
</style>
