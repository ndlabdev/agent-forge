import type { AdminAgentOut, ConfirmAction } from '~/types/admin'
import { getErrorMessage } from '~/utils/error'

export function useAdminAgentActions() {
  const toast = useToast()
  const { mutateAsync: moderateAgent, isPending } = useAdminModerateAgentMutation()
  const updatingAgentId = ref<string | null>(null)

  // ── Confirm modal state ─────────────────────────────────
  const confirmOpen = ref(false)
  const pendingAction = ref<ConfirmAction | null>(null)

  function requestConfirm(action: ConfirmAction) {
    pendingAction.value = action
    confirmOpen.value = true
  }

  async function executeConfirm() {
    if (!pendingAction.value) return
    try {
      await pendingAction.value.onConfirm()
    } finally {
      confirmOpen.value = false
      pendingAction.value = null
    }
  }

  function cancelConfirm() {
    confirmOpen.value = false
    pendingAction.value = null
  }

  // ── Core exec ───────────────────────────────────────────
  async function exec(agentId: string, data: Record<string, unknown>, successMsg: string) {
    updatingAgentId.value = agentId
    try {
      await moderateAgent({ agentId, data })
      toast.add({ title: successMsg, color: 'success' })
    } catch (err: unknown) {
      toast.add({ title: 'Failed', description: getErrorMessage(err), color: 'error' })
    } finally {
      updatingAgentId.value = null
    }
  }

  // ── Actions with confirm ────────────────────────────────
  function toggleActive(agent: AdminAgentOut) {
    // Deleted by its owner: turning it on is their restore (docs/AGENTS_UI_PLAN.md §7).
    if (agent.deleted === 'in_trash') {
      requestConfirm({
        title: 'Restore Agent',
        subtitle: 'You can turn it off again',
        description: `Its owner deleted "${agent.name}". Restoring it takes it out of their Recently deleted and turns back on the schedules the delete paused, from now.`,
        confirmLabel: 'Restore',
        confirmColor: 'success',
        onConfirm: () => exec(agent.id, { is_active: true }, 'Agent restored')
      })
      return
    }
    requestConfirm({
      title: agent.is_active ? 'Deactivate Agent' : 'Activate Agent',
      subtitle: agent.is_active ? 'You can turn it back on' : 'You can turn it off again',
      description: agent.is_active
        ? `Are you sure you want to deactivate "${agent.name}"? It will no longer be able to run.`
        : `Are you sure you want to activate "${agent.name}"? It will be able to run again.`,
      confirmLabel: agent.is_active ? 'Deactivate' : 'Activate',
      confirmColor: agent.is_active ? 'error' : 'success',
      onConfirm: () => exec(agent.id, { is_active: !agent.is_active }, agent.is_active ? 'Agent deactivated' : 'Agent activated')
    })
  }

  function togglePublic(agent: AdminAgentOut) {
    requestConfirm({
      title: agent.is_public ? 'Remove from Marketplace' : 'Publish to Marketplace',
      subtitle: 'You can change this back',
      description: agent.is_public
        ? `Remove "${agent.name}" from the public marketplace?`
        : `Make "${agent.name}" visible on the public marketplace?`,
      confirmLabel: agent.is_public ? 'Remove' : 'Publish',
      confirmColor: agent.is_public ? 'warning' : 'primary',
      onConfirm: () => exec(agent.id, { is_public: !agent.is_public }, agent.is_public ? 'Removed from marketplace' : 'Published to marketplace')
    })
  }

  function getDropdownItems(agent: AdminAgentOut) {
    return [
      [
        {
          label: agent.is_public ? 'Remove from Marketplace' : 'Publish to Marketplace',
          icon: agent.is_public ? 'i-lucide-eye-off' : 'i-lucide-eye',
          onSelect: () => { togglePublic(agent) }
        }
      ],
      // Deleted for good by its owner: nothing to turn back on.
      agent.deleted === 'for_good'
        ? []
        : [
            {
              label: agent.is_active ? 'Deactivate' : agent.deleted ? 'Restore' : 'Activate',
              icon: agent.is_active ? 'i-lucide-power-off' : agent.deleted ? 'i-lucide-undo-2' : 'i-lucide-power',
              color: agent.is_active ? 'error' as const : 'success' as const,
              onSelect: () => { toggleActive(agent) }
            }
          ]
    ].filter(group => group.length)
  }

  return {
    updatingAgentId: readonly(updatingAgentId),
    isPending,
    // Confirm modal
    confirmOpen: readonly(confirmOpen),
    pendingAction: readonly(pendingAction),
    executeConfirm,
    cancelConfirm,
    // Actions
    toggleActive,
    togglePublic,
    getDropdownItems
  }
}
