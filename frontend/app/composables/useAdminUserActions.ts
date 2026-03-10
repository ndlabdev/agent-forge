import { useAdminUpdateUserMutation } from '~/queries/useAdmin'
import type { AdminUserOut } from '~/types/admin'
import { getErrorMessage } from '~/utils/error'

export function useAdminUserActions() {
  const toast = useToast()
  const { mutateAsync: updateUser, isPending } = useAdminUpdateUserMutation()
  const updatingUserId = ref<string | null>(null)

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

  function toggleActive(user: AdminUserOut) {
    return exec(user.id, { is_active: !user.is_active }, user.is_active ? 'User banned' : 'User unbanned')
  }

  function toggleAdmin(user: AdminUserOut) {
    return exec(user.id, { is_admin: !user.is_admin }, user.is_admin ? 'Admin revoked' : 'Admin granted')
  }

  function toggleVerified(user: AdminUserOut) {
    return exec(user.id, { is_verified: !user.is_verified }, user.is_verified ? 'Verification removed' : 'User verified')
  }

  function changeTier(userId: string, tier: string) {
    return exec(userId, { tier }, `Tier changed to ${tier}`)
  }

  function getDropdownItems(user: AdminUserOut) {
    return [
      [
        {
          label: user.is_admin ? 'Revoke Admin' : 'Make Admin',
          icon: user.is_admin ? 'i-lucide-shield-off' : 'i-lucide-shield',
          onSelect: () => { toggleAdmin(user) }
        },
        {
          label: user.is_verified ? 'Remove Verified' : 'Verify User',
          icon: user.is_verified ? 'i-lucide-badge-x' : 'i-lucide-badge-check',
          onSelect: () => { toggleVerified(user) }
        }
      ],
      [
        { label: 'Set Free', icon: 'i-lucide-circle-user', onSelect: () => { changeTier(user.id, 'free') }, disabled: user.tier === 'free' },
        { label: 'Set Pro', icon: 'i-lucide-crown', onSelect: () => { changeTier(user.id, 'pro') }, disabled: user.tier === 'pro' },
        { label: 'Set Business', icon: 'i-lucide-gem', onSelect: () => { changeTier(user.id, 'business') }, disabled: user.tier === 'business' }
      ],
      [
        {
          label: user.is_active ? 'Ban User' : 'Unban User',
          icon: user.is_active ? 'i-lucide-ban' : 'i-lucide-check-circle',
          color: user.is_active ? 'error' as const : 'success' as const,
          onSelect: () => { toggleActive(user) }
        }
      ]
    ]
  }

  return {
    updatingUserId: readonly(updatingUserId),
    isPending,
    toggleActive,
    toggleAdmin,
    toggleVerified,
    changeTier,
    getDropdownItems
  }
}
