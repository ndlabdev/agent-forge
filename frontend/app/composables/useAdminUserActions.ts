import { useAdminUpdateUserMutation } from '~/queries/useAdmin'
import type { AdminUserOut } from '~/types/admin'
import type { UserOut } from '~/types/user'
import type { ApiResponse } from '~/types/api'
import { queryKeys } from '~/queries/keys'
import { getErrorMessage } from '~/utils/error'

export interface ConfirmAction {
  title: string
  description: string
  confirmLabel: string
  confirmColor: 'error' | 'primary' | 'success' | 'warning'
  onConfirm: () => Promise<void>
}

export function useAdminUserActions() {
  const toast = useToast()
  const queryClient = useQueryClient()
  const { mutateAsync: updateUser, isPending } = useAdminUpdateUserMutation()
  const updatingUserId = ref<string | null>(null)

  const currentUserId = computed(() => {
    const data = queryClient.getQueryData<ApiResponse<UserOut>>(queryKeys.user.me)
    return data?.data?.id
  })

  function isSelf(user: AdminUserOut) {
    return user.id === currentUserId.value
  }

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
  async function exec(userId: string, data: Record<string, unknown>, successMsg: string) {
    updatingUserId.value = userId
    try {
      await updateUser({ userId, data })
      toast.add({ title: successMsg, color: 'success' })
    } catch (err: unknown) {
      toast.add({ title: 'Failed', description: getErrorMessage(err), color: 'error' })
    } finally {
      updatingUserId.value = null
    }
  }

  // ── Actions with confirm ────────────────────────────────
  function toggleActive(user: AdminUserOut) {
    if (isSelf(user)) {
      toast.add({ title: 'You cannot ban yourself', color: 'warning' })
      return
    }

    requestConfirm({
      title: user.is_active ? 'Ban User' : 'Unban User',
      description: user.is_active
        ? `Are you sure you want to ban ${user.email}? They will lose access to the platform.`
        : `Are you sure you want to unban ${user.email}? They will regain access to the platform.`,
      confirmLabel: user.is_active ? 'Ban' : 'Unban',
      confirmColor: user.is_active ? 'error' : 'success',
      onConfirm: () => exec(user.id, { is_active: !user.is_active }, user.is_active ? 'User banned' : 'User unbanned')
    })
  }

  function toggleAdmin(user: AdminUserOut) {
    if (isSelf(user)) {
      toast.add({ title: 'You cannot change your own admin role', color: 'warning' })
      return
    }

    requestConfirm({
      title: user.is_admin ? 'Revoke Admin' : 'Grant Admin',
      description: user.is_admin
        ? `Remove admin privileges from ${user.email}?`
        : `Grant admin privileges to ${user.email}? They will have full access to the admin panel.`,
      confirmLabel: user.is_admin ? 'Revoke' : 'Grant',
      confirmColor: user.is_admin ? 'warning' : 'primary',
      onConfirm: () => exec(user.id, { is_admin: !user.is_admin }, user.is_admin ? 'Admin revoked' : 'Admin granted')
    })
  }

  function toggleVerified(user: AdminUserOut) {
    requestConfirm({
      title: user.is_verified ? 'Remove Verification' : 'Verify User',
      description: user.is_verified
        ? `Remove verified badge from ${user.email}?`
        : `Mark ${user.email} as verified?`,
      confirmLabel: user.is_verified ? 'Remove' : 'Verify',
      confirmColor: user.is_verified ? 'warning' : 'primary',
      onConfirm: () => exec(user.id, { is_verified: !user.is_verified }, user.is_verified ? 'Verification removed' : 'User verified')
    })
  }

  function changeTier(user: AdminUserOut, tier: string) {
    requestConfirm({
      title: 'Change Tier',
      description: `Change ${user.email} from ${user.tier} to ${tier}?`,
      confirmLabel: `Set ${tier}`,
      confirmColor: 'primary',
      onConfirm: () => exec(user.id, { tier }, `Tier changed to ${tier}`)
    })
  }

  function getDropdownItems(user: AdminUserOut) {
    const self = isSelf(user)

    return [
      [
        {
          label: user.is_admin ? 'Revoke Admin' : 'Make Admin',
          icon: user.is_admin ? 'i-lucide-shield-off' : 'i-lucide-shield',
          disabled: self,
          onSelect: () => { toggleAdmin(user) }
        },
        {
          label: user.is_verified ? 'Remove Verified' : 'Verify User',
          icon: user.is_verified ? 'i-lucide-badge-x' : 'i-lucide-badge-check',
          onSelect: () => { toggleVerified(user) }
        }
      ],
      [
        { label: 'Set Free', icon: 'i-lucide-circle-user', onSelect: () => { changeTier(user, 'free') }, disabled: user.tier === 'free' },
        { label: 'Set Pro', icon: 'i-lucide-crown', onSelect: () => { changeTier(user, 'pro') }, disabled: user.tier === 'pro' },
        { label: 'Set Business', icon: 'i-lucide-gem', onSelect: () => { changeTier(user, 'business') }, disabled: user.tier === 'business' }
      ],
      [
        {
          label: user.is_active ? 'Ban User' : 'Unban User',
          icon: user.is_active ? 'i-lucide-ban' : 'i-lucide-check-circle',
          color: user.is_active ? 'error' as const : 'success' as const,
          disabled: self,
          onSelect: () => { toggleActive(user) }
        }
      ]
    ]
  }

  return {
    updatingUserId: readonly(updatingUserId),
    isPending,
    // Confirm modal
    confirmOpen: readonly(confirmOpen),
    pendingAction: readonly(pendingAction),
    executeConfirm,
    cancelConfirm,
    // Actions
    toggleActive,
    toggleAdmin,
    toggleVerified,
    changeTier,
    getDropdownItems
  }
}
