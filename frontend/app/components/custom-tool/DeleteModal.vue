<script setup lang="ts">
import type { CustomToolOut } from '~/types/custom-tool'
import { useDeleteCustomToolMutation } from '~/queries/useCustomTools'

const props = defineProps<{
  tool: CustomToolOut | null
}>()

const emit = defineEmits<{
  close: []
  deleted: []
}>()

const toast = useToast()
const deleteTool = useDeleteCustomToolMutation()

const open = ref(false)

watch(() => props.tool, (val) => {
  open.value = !!val
})

function close() {
  open.value = false
}

async function confirmDelete() {
  if (!props.tool) return
  try {
    await deleteTool.mutateAsync(props.tool.id)
    toast.add({ title: 'Custom tool deleted', color: 'success' })
    emit('deleted')
  } catch (err: unknown) {
    const msg = getErrorMessage(err, 'Failed to delete custom tool.')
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
            Delete Custom Tool
          </h3>
        </template>
        <p class="text-sm text-muted">
          Are you sure you want to delete <strong>{{ tool?.display_name }}</strong>?
          Agents using this tool will no longer be able to call it.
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
              :loading="deleteTool.isPending.value"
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
