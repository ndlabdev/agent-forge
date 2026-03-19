<script setup lang="ts">
import type { McpServerCreate, McpServerUpdate } from '~/types/mcp-server'
import { useCreateMcpServerMutation } from '~/queries/useMcpServers'

definePageMeta({ middleware: 'auth' })

const toast = useToast()
const createServer = useCreateMcpServerMutation()

async function onCreate(data: McpServerCreate | McpServerUpdate) {
  try {
    await createServer.mutateAsync(data as McpServerCreate)
    toast.add({ title: 'MCP server added', color: 'success' })
    await navigateTo('/mcp-servers')
  } catch (err: unknown) {
    const msg = getErrorMessage(err, 'Failed to add MCP server.')
    toast.add({ title: 'Error', description: msg, color: 'error' })
  }
}
</script>

<template>
  <UDashboardPanel id="mcp-servers-new">
    <template #header>
      <UDashboardNavbar title="Add MCP Server">
        <template #leading>
          <UDashboardSidebarCollapse />
        </template>
      </UDashboardNavbar>
    </template>

    <template #body>
      <div class="max-w-2xl">
        <UButton
          to="/mcp-servers"
          icon="i-lucide-arrow-left"
          color="neutral"
          variant="ghost"
          size="sm"
          class="mb-4"
        >
          Back to servers
        </UButton>

        <McpServerForm
          :loading="createServer.isPending.value"
          @submit="onCreate"
        />
      </div>
    </template>
  </UDashboardPanel>
</template>
