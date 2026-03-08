<script setup lang="ts">
import type { WorkflowOut } from '~/types/workflow'
import { useDeleteWorkflowMutation } from '~/queries/useWorkflows'

const props = defineProps<{
  workflow: WorkflowOut | null
}>()

const emit = defineEmits<{
  close: []
  deleted: []
}>()

const toast = useToast()
const deleteWorkflow = useDeleteWorkflowMutation()

const open = ref(false)

watch(() => props.workflow, (val) => {
  open.value = !!val
})

function close() {
  open.value = false
}

async function confirmDelete() {
  if (!props.workflow) return
  try {
    await deleteWorkflow.mutateAsync(props.workflow.id)
    toast.add({ title: 'Workflow deleted', color: 'success' })
    emit('deleted')
  } catch {
    toast.add({ title: 'Failed to delete workflow', color: 'error' })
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
            Delete Workflow
          </h3>
        </template>
        <p class="text-sm text-muted">
          Are you sure you want to delete <strong>{{ workflow?.name }}</strong>?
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
              :loading="deleteWorkflow.isPending.value"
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
