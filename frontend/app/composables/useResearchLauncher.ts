import { usePlanResearchMutation, useStartRunMutation } from '~/queries/useRuns'
import type { ResearchAnswer, ResearchDepth, ResearchPlan, ResearchPlanResponse } from '~/types/run'

/**
 * Deep Research launch flow shared by every place a run starts (agent Run
 * tab, New Run modal): research on/off, depth, plan review (one planning
 * call — no run, no credits until Start), and starting from a reviewed plan
 * or directly. The draft is dropped whenever the agent, task, depth or mode
 * changes, so a plan is never run against a question it wasn't made for.
 */
export function useResearchLauncher(
  agentId: MaybeRefOrGetter<string>,
  task: MaybeRefOrGetter<string>,
  options: { onStarted?: (runId: string) => void } = {}
) {
  const toast = useToast()
  const enabled = ref(false)
  const depth = ref<ResearchDepth>('quick')
  const draft = ref<ResearchPlanResponse | null>(null)

  const planMutation = usePlanResearchMutation(agentId)
  const startMutation = useStartRunMutation(agentId)

  watch([() => toValue(agentId), () => toValue(task), depth, enabled], () => {
    draft.value = null
  })

  const selectedDepth = computed(() => RESEARCH_DEPTHS.find(d => d.value === depth.value)!)

  async function plan(answers?: ResearchAnswer[]) {
    const question = toValue(task).trim()
    if (!question || !toValue(agentId)) return
    try {
      const res = await planMutation.mutateAsync({ task: question, depth: depth.value, answers })
      draft.value = res.data
    } catch (err: unknown) {
      const code = getErrorCode(err)
      toast.add({
        title: code === 'RESEARCH_DEPTH_NOT_ALLOWED' ? 'Upgrade needed' : 'Could not draft a plan',
        description: getErrorMessage(err),
        color: 'error'
      })
    }
  }

  async function start(reviewed?: { plan: ResearchPlan, answers: ResearchAnswer[] }) {
    const question = toValue(task).trim()
    if (!question || !toValue(agentId)) return
    try {
      const res = await startMutation.mutateAsync({
        task: question,
        research: { depth: depth.value, include_kb: true, ...(reviewed ?? {}) }
      })
      draft.value = null
      options.onStarted?.(res.data.id)
      await navigateTo(`/runs/${res.data.id}`)
    } catch (err: unknown) {
      const code = getErrorCode(err)
      toast.add({
        title: code === 'RESEARCH_DEPTH_NOT_ALLOWED'
          ? 'Upgrade needed'
          : code === 'RESEARCH_PLAN_INVALID' ? 'Plan not accepted' : 'Error',
        description: getErrorMessage(err, 'Failed to start research.'),
        color: 'error'
      })
    }
  }

  return {
    enabled,
    depth,
    draft,
    selectedDepth,
    planning: computed(() => planMutation.isPending.value),
    starting: computed(() => startMutation.isPending.value),
    plan,
    start,
    discard: () => { draft.value = null }
  }
}
