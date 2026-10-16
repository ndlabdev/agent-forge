import { useAgentQuery } from '~/queries/useAgents'
import { useUserTier } from '~/composables/useUserTier'
import type { UserTier } from '~/utils/constants'

/** Provided by the agent page: its plan, for components deep inside it (the step editor). */
export const AGENT_PLAN_KEY = Symbol('agent-plan') as InjectionKey<ComputedRef<UserTier>>

/**
 * The plan an agent's Pro features go by — its organization's, else the
 * person's own — as the server decides it (core/agent_access.plan_of, sent
 * by GET /agents/{id}). Uses the agent query the page already holds.
 * `ready` is false until it is known, so a gate doesn't flash "Upgrade".
 */
export function useAgentPlan(agentId: MaybeRefOrGetter<string | null | undefined>) {
  const id = computed(() => toValue(agentId) ?? '')
  const { data } = useAgentQuery(() => id.value, () => !!id.value)
  const { tier: userTier } = useUserTier()
  const ready = computed(() => !!data.value?.data)
  const plan = computed<UserTier>(() => {
    const p = data.value?.data?.plan
    return p === 'free' || p === 'pro' || p === 'business' ? p : userTier.value
  })
  const blocked = computed(() => ready.value && plan.value === 'free')
  return { plan, ready, blocked }
}
