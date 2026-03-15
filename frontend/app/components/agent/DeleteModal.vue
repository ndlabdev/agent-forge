<script setup lang="ts">
import type { AgentOut } from '~/types/agent'
import { useDeleteAgentMutation } from '~/queries/useAgents'

const props = defineProps<{
  agent: AgentOut | null
}>()

const emit = defineEmits<{
  close: []
  deleted: []
}>()

const toast = useToast()
const deleteAgent = useDeleteAgentMutation()

const open = ref(false)

watch(() => props.agent, (val) => {
  open.value = !!val
})

function close() {
  open.value = false
}

async function confirmDelete() {
  if (!props.agent) return
  try {
    await deleteAgent.mutateAsync(props.agent.id)
    toast.add({ title: 'Agent deleted', color: 'success' })
    emit('deleted')
  } catch (err: unknown) {
    const msg = getErrorMessage(err, 'Failed to delete agent.')
    toast.add({ title: 'Error', description: msg, color: 'error' })
  } finally {
    close()
  }
}
</script>

<template>
  <UModal
    :open="open"
    @close="close"
    @after:leave="emit('close')"
  >
    <template #content>
      <UCard>
        <template #header>
          <h3 class="text-base font-semibold">
            Delete Agent
          </h3>
        </template>
        <p class="text-sm text-muted">
          Are you sure you want to delete <strong>{{ agent?.name }}</strong>?
          This action cannot be undone.
        </p>
        <template #footer>
          <div class="flex justify-end gap-3">
            <UButton
              color="neutral"
              variant="outline"
              @click="close"
            >
              Cancel
            </UButton>
            <UButton
              color="error"
              :loading="deleteAgent.isPending.value"
              @click="confirmDelete"
            >
              Delete
            </UButton>
          </div>
        </template>
      </UCard>
    </template>
  </UModal>
</template>
