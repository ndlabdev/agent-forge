<script setup lang="ts">
import type { McpServerCreate, McpServerUpdate } from '~/types/mcp-server'
import { useCreateMcpServerMutation } from '~/queries/useMcpServers'
import { useUserQuery } from '~/queries/useUser'

definePageMeta({ middleware: 'auth' })

const { data: userData } = useUserQuery()
const userTier = computed(() => userData.value?.data?.tier ?? 'free')
const tierBlocked = computed(() => userTier.value === 'free')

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
      <div
        v-if="tierBlocked"
        class="flex flex-col items-center justify-center gap-3 rounded-xl border border-default bg-muted/20 p-8 text-center"
      >
        <UIcon
          name="i-lucide-lock"
          class="size-8 text-muted"
        />
        <div>
          <p class="text-sm font-semibold">
            Upgrade to Pro
          </p>
          <p class="text-xs text-muted mt-1">
            Connect external MCP servers to extend your agents' capabilities.
          </p>
        </div>
        <UButton
          to="/settings/billing"
          size="sm"
          color="primary"
        >
          View Plans
        </UButton>
      </div>
      <div
        v-else
        class="max-w-2xl"
      >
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
