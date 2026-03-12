import { useAdminToggleToolMutation, useAdminUpdateToolMutation } from '~/queries/useAdmin'
import type { AdminToolOut, AdminToolUpdate } from '~/types/admin'
import { getErrorMessage } from '~/utils/error'

export function useAdminToolActions() {
  const toast = useToast()
  const togglingToolId = ref<string | null>(null)

  const toggleMutation = useAdminToggleToolMutation()
  const updateMutation = useAdminUpdateToolMutation()

  // ── Confirm modal state ──────────────────────────────────
  const confirmOpen = ref(false)
  const pendingAction = ref<{
    title: string
    description: string
    confirmLabel: string
    confirmColor: 'error' | 'primary'
    execute: () => Promise<void>
  } | null>(null)

  async function toggleActive(tool: AdminToolOut) {
    pendingAction.value = {
      title: tool.is_active ? 'Deactivate Tool' : 'Activate Tool',
      description: tool.is_active
        ? `Deactivating "${tool.display_name}" will prevent agents from using it. Existing agents with this tool will skip it during runs.`
        : `Activating "${tool.display_name}" will make it available for agents to use.`,
      confirmLabel: tool.is_active ? 'Deactivate' : 'Activate',
      confirmColor: tool.is_active ? 'error' : 'primary',
      execute: async () => {
        togglingToolId.value = tool.id
        try {
          await toggleMutation.mutateAsync(tool.id)
          toast.add({
            title: `Tool ${tool.is_active ? 'deactivated' : 'activated'}`,
            color: 'success'
          })
        } catch (err: unknown) {
          toast.add({
            title: 'Failed to toggle tool',
            description: getErrorMessage(err),
            color: 'error'
          })
        } finally {
          togglingToolId.value = null
        }
      }
    }
    confirmOpen.value = true
  }

  async function updateTool(toolId: string, data: AdminToolUpdate) {
    try {
      await updateMutation.mutateAsync({ toolId, data })
      toast.add({ title: 'Tool updated', color: 'success' })
    } catch (err: unknown) {
      toast.add({
        title: 'Failed to update tool',
        description: getErrorMessage(err),
        color: 'error'
      })
    }
  }

  async function executeConfirm() {
    if (pendingAction.value) {
      await pendingAction.value.execute()
    }
    confirmOpen.value = false
    pendingAction.value = null
  }

  function cancelConfirm() {
    confirmOpen.value = false
    pendingAction.value = null
  }

  const isPending = computed(() => toggleMutation.isPending.value || updateMutation.isPending.value)

  return {
    togglingToolId,
    toggleActive,
    updateTool,
    confirmOpen,
    pendingAction,
    executeConfirm,
    cancelConfirm,
    isPending
  }
}
