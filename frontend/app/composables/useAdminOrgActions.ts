import { useAdminModerateOrgMutation } from '~/queries/useAdmin'
import type { AdminOrgOut } from '~/types/admin'
import { getErrorMessage } from '~/utils/error'

export interface ConfirmAction {
  title: string
  description: string
  confirmLabel: string
  confirmColor: 'error' | 'primary' | 'success' | 'warning'
  onConfirm: () => Promise<void>
}

export function useAdminOrgActions() {
  const toast = useToast()
  const { mutateAsync: moderateOrg, isPending } = useAdminModerateOrgMutation()
  const updatingOrgId = ref<string | null>(null)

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
  async function exec(orgId: string, data: Record<string, unknown>, successMsg: string) {
    updatingOrgId.value = orgId
    try {
      await moderateOrg({ orgId, data })
      toast.add({ title: successMsg, color: 'success' })
    } catch (err: unknown) {
      toast.add({ title: 'Failed', description: getErrorMessage(err), color: 'error' })
    } finally {
      updatingOrgId.value = null
    }
  }

  // ── Actions with confirm ────────────────────────────────
  function toggleActive(org: AdminOrgOut) {
    requestConfirm({
      title: org.is_active ? 'Deactivate Organization' : 'Activate Organization',
      description: org.is_active
        ? `Are you sure you want to deactivate "${org.name}"? Members will lose access.`
        : `Are you sure you want to activate "${org.name}"?`,
      confirmLabel: org.is_active ? 'Deactivate' : 'Activate',
      confirmColor: org.is_active ? 'error' : 'success',
      onConfirm: () => exec(org.id, { is_active: !org.is_active }, org.is_active ? 'Organization deactivated' : 'Organization activated')
    })
  }

  function getDropdownItems(org: AdminOrgOut) {
    return [
      [
        {
          label: org.is_active ? 'Deactivate' : 'Activate',
          icon: org.is_active ? 'i-lucide-power-off' : 'i-lucide-power',
          color: org.is_active ? 'error' as const : 'success' as const,
          onSelect: () => { toggleActive(org) }
        }
      ]
    ]
  }

  return {
    updatingOrgId: readonly(updatingOrgId),
    isPending,
    // Confirm modal
    confirmOpen: readonly(confirmOpen),
    pendingAction: readonly(pendingAction),
    executeConfirm,
    cancelConfirm,
    // Actions
    toggleActive,
    getDropdownItems
  }
}
