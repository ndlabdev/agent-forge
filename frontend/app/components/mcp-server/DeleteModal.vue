<script setup lang="ts">
import type { McpServerOut } from '~/types/mcp-server'
import { useDeleteMcpServerMutation } from '~/queries/useMcpServers'

const props = defineProps<{
  server: McpServerOut | null
}>()

const emit = defineEmits<{
  close: []
  deleted: []
}>()

const toast = useToast()
const deleteServer = useDeleteMcpServerMutation()

const open = ref(false)

watch(() => props.server, (val) => {
  open.value = !!val
})

function close() {
  open.value = false
}

async function confirmDelete() {
  if (!props.server) return
  try {
    await deleteServer.mutateAsync(props.server.id)
    toast.add({ title: 'MCP server deleted', color: 'success' })
    emit('deleted')
  } catch (err: unknown) {
    const msg = getErrorMessage(err, 'Failed to delete MCP server.')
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
            Delete MCP Server
          </h3>
        </template>
        <p class="text-sm text-muted">
          Are you sure you want to delete <strong>{{ server?.name }}</strong>?
          All discovered tools from this server will be removed from your agents.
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
              :loading="deleteServer.isPending.value"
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
