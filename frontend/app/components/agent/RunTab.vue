<script setup lang="ts">
import { useRunsQuery, useStartRunMutation } from '~/queries/useRuns'
import { useCreditsQuery } from '~/queries/useCredits'
import type { ResearchAnswer, ResearchPlan } from '~/types/run'

const props = defineProps<{
  agentId: string
}>()

const toast = useToast()
const startRun = useStartRunMutation(props.agentId)
// An agent with steps takes a text task only: no files, no Deep Research, no debug mode.
const { data: agentData } = useAgentQuery(() => props.agentId)
const isMultiStep = computed(() => !!agentData.value?.data?.pipeline?.length)
const { data: credits } = useCreditsQuery()
const { plan: userTier } = useAgentPlan(() => props.agentId)
// Prefilled from a link (the Gallery's "Try it"); it still waits for Run.
const route = useRoute()
const task = ref(typeof route.query.task === 'string' ? route.query.task.slice(0, 10_000) : '')
const files = ref<File[]>([])
const debugMode = ref(false)

// Deep Research: a long, cited report instead of a single agent answer.
const research = useResearchLauncher(() => props.agentId, task, {
  onStarted: () => { task.value = '' }
})
const { enabled: researchMode, depth: researchDepth, draft } = research

const hasCredits = computed(() => credits.value > 0)
// A hint in its own words (docs/AGENTS_UI_PLAN.md §3.3), not one generic example for every agent.
const placeholder = computed(() => {
  const d = agentData.value?.data?.description?.trim()
  return d ? `Give it a task. What it does: ${d}` : 'Describe the task: what you need, and anything it should know.'
})
// Its last few runs, under the box (§3.3).
const recentQ = useRunsQuery(computed(() => ({ agent: props.agentId })))
const recent = computed(() => (recentQ.data.value?.pages[0]?.data ?? []).slice(0, 5))
const canRun = computed(() => task.value.trim().length > 0 && hasCredits.value)

function onStartPlan(plan: ResearchPlan, answers: ResearchAnswer[]) {
  research.start({ plan, answers })
}

async function onRun() {
  if (!canRun.value) return
  if (researchMode.value) {
    await research.start()
    return
  }
  try {
    const res = await startRun.mutateAsync({
      task: task.value.trim(),
      files: files.value.length > 0 ? files.value : undefined,
      debug: debugMode.value
    })
    task.value = ''
    files.value = []
    await navigateTo(`/runs/${res.data.id}`)
  } catch (err: unknown) {
    const code = getErrorCode(err)
    const msg = getErrorMessage(err, 'Failed to start run.')
    const title = code === 'IMAGE_LIMIT_EXCEEDED' || code === 'IMAGE_SIZE_EXCEEDED'
      ? 'Image limit'
      : 'Error'
    toast.add({ title, description: msg, color: 'error' })
  }
}

function onKeydown(e: KeyboardEvent) {
  if ((e.metaKey || e.ctrlKey) && e.key === 'Enter') {
    e.preventDefault()
    if (researchMode.value) {
      if (canRun.value && !draft.value) research.plan()
    } else {
      onRun()
    }
  }
}
</script>

<template>
  <div
    v-if="!hasCredits"
    class="flex items-center gap-2 rounded-lg bg-amber-50 dark:bg-amber-950/30 border border-amber-200 dark:border-amber-800 px-4 py-3 mb-4"
  >
    <UIcon
      name="i-lucide-circle-alert"
      class="w-4 h-4 text-amber-600 dark:text-amber-400 shrink-0"
    />
    <p class="text-sm text-amber-700 dark:text-amber-300">
      You have no credits remaining.
      <NuxtLink
        to="/settings/billing"
        class="font-medium underline underline-offset-2"
      >
        Add credits
      </NuxtLink>
      to run this agent.
    </p>
  </div>

  <RunResearchToggle
    v-if="!isMultiStep"
    v-model:enabled="researchMode"
    v-model:depth="researchDepth"
    class="mb-3"
  />

  <UTextarea
    v-model="task"
    :placeholder="researchMode
      ? 'Ask a big question, e.g. Compare the leading vector databases for a SaaS startup in 2026 — performance, cost, when to choose which'
      : placeholder"
    :rows="5"
    class="w-full"
    @keydown="onKeydown"
  />

  <CommonFileDropZone
    v-if="!researchMode && !isMultiStep"
    v-model:files="files"
    :tier="userTier"
    class="mt-3"
  />
  <p
    v-else
    class="mt-2 text-xs text-muted"
  >
    Uses {{ research.selectedDepth.value.creditMultiplier }}× the agent model's credits · runs in the background — you'll be notified when the report is ready.
    <template v-if="researchDepth === 'quick'">
      <br>Quick skips the gap-filling round — for comparisons or full market data (competitors, totals), choose Standard.
    </template>
  </p>

  <RunResearchPlanEditor
    v-if="researchMode && draft"
    :draft="draft"
    :starting="research.starting.value"
    :replanning="research.planning.value"
    @start="onStartPlan"
    @replan="research.plan"
    @discard="research.discard"
  />

  <div class="flex items-center justify-between mt-4">
    <div class="flex items-center gap-4">
      <template v-if="researchMode">
        <UButton
          icon="i-lucide-list-checks"
          :loading="research.planning.value && !draft"
          :disabled="!canRun || !!draft"
          @click="research.plan()"
        >
          Review plan
        </UButton>
        <UButton
          variant="ghost"
          color="neutral"
          icon="i-lucide-telescope"
          :loading="research.starting.value && !draft"
          :disabled="!canRun || !!draft"
          title="Skip the review — the plan is made and run in one go"
          @click="onRun"
        >
          Start now
        </UButton>
      </template>
      <UButton
        v-else
        icon="i-lucide-play"
        :loading="startRun.isPending.value"
        :disabled="!canRun"
        @click="onRun"
      >
        Run Agent
      </UButton>
      <label
        v-if="!researchMode && !isMultiStep"
        class="flex items-center gap-2 cursor-pointer"
      >
        <USwitch
          v-model="debugMode"
          size="xs"
        />
        <span
          class="text-xs text-toned flex items-center gap-1"
          title="Keeps a full trace of the run, for finding out why it did something"
        >
          <UIcon
            name="i-lucide-bug"
            class="size-3"
          />
          Debug
        </span>
      </label>
    </div>
    <kbd class="hidden sm:inline text-xs text-toned">
      ⌘ Enter
    </kbd>
  </div>

  <section
    v-if="recent.length"
    class="mt-8 space-y-2"
    data-testid="agent-recent-runs"
  >
    <div class="flex items-center justify-between">
      <h3 class="text-sm font-semibold">
        Recent runs
      </h3>
      <NuxtLink
        :to="{ path: '/runs', query: { agent: agentId } }"
        class="text-xs underline underline-offset-2"
      >All its runs</NuxtLink>
    </div>
    <ul class="divide-y divide-default rounded-xl border border-default">
      <li
        v-for="r in recent"
        :key="r.id"
        class="flex items-center gap-3 px-3 py-2"
      >
        <NuxtLink
          :to="`/runs/${r.id}`"
          class="text-sm truncate min-w-0 flex-1 underline-offset-2 hover:underline"
        >
          {{ r.task }}
        </NuxtLink>
        <span class="text-xs text-toned shrink-0">{{ formatTimeAgo(r.created_at) }}</span>
        <RunStatusBadge
          :status="r.status"
          class="shrink-0"
        />
      </li>
    </ul>
  </section>
</template>
