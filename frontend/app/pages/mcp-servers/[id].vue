<script setup lang="ts">
import type { McpServerDetailOut, McpServerUpdate, McpTestResponse } from '~/types/mcp-server'

definePageMeta({ middleware: 'auth' })

const route = useRoute()
const id = computed(() => route.params.id as string)

const toast = useToast()
const { data: serverData, isLoading, isError } = useMcpServerQuery(id)
const updateServer = useUpdateMcpServerMutation(id)
const discoverTools = useDiscoverMcpToolsMutation(id)
const testServer = useTestMcpServerMutation(id)

const server = computed(() => serverData.value?.data ?? null)
const tools = computed(() => server.value?.tools ?? [])

const deleteTarget = ref<McpServerDetailOut | null>(null)
const deleteServer = useDeleteMcpServerMutation()

const activeTab = ref('configuration')
const tabs = [
  { label: 'Configuration', value: 'configuration', icon: 'i-lucide-settings' },
  { label: 'Tools', value: 'tools', icon: 'i-lucide-wrench' },
  { label: 'Test', value: 'test', icon: 'i-lucide-zap' }
]

const testResult = ref<McpTestResponse | null>(null)

async function onUpdate(data: McpServerUpdate) {
  try {
    await updateServer.mutateAsync(data)
    toast.add({ title: 'MCP server updated', color: 'success' })
  } catch (err: unknown) {
    const msg = getErrorMessage(err, 'Failed to update MCP server.')
    toast.add({ title: 'Error', description: msg, color: 'error' })
  }
}

async function onDiscover() {
  try {
    const res = await discoverTools.mutateAsync()
    const data = res.data
    toast.add({
      title: 'Discovery complete',
      description: `Found ${data.tools_found} tools (${data.tools_added} added, ${data.tools_removed} removed)`,
      color: 'success'
    })
  } catch (err: unknown) {
    const msg = getErrorMessage(err, 'Failed to discover tools.')
    toast.add({ title: 'Error', description: msg, color: 'error' })
  }
}

async function onTest() {
  testResult.value = null
  try {
    const res = await testServer.mutateAsync()
    testResult.value = res.data
  } catch (err: unknown) {
    const msg = getErrorMessage(err, 'Failed to test server.')
    toast.add({ title: 'Error', description: msg, color: 'error' })
  }
}

async function confirmDelete() {
  if (!deleteTarget.value) return
  try {
    await deleteServer.mutateAsync(deleteTarget.value.id)
    toast.add({ title: 'MCP server deleted', color: 'success' })
    await navigateTo('/mcp-servers')
  } catch (err: unknown) {
    const msg = getErrorMessage(err, 'Failed to delete MCP server.')
    toast.add({ title: 'Error', description: msg, color: 'error' })
  } finally {
    deleteTarget.value = null
  }
}
</script>

<template>
  <div>
    <UDashboardPanel id="mcp-server-detail">
      <template #header>
        <UDashboardNavbar>
          <template #leading>
            <UDashboardSidebarCollapse />
          </template>

          <template #title>
            <div class="flex items-center gap-2.5">
              <UButton
                to="/mcp-servers"
                icon="i-lucide-arrow-left"
                color="neutral"
                variant="ghost"
                size="xs"
              />
              <USeparator
                orientation="vertical"
                class="h-4"
              />
              <template v-if="server">
                <span class="text-sm font-semibold truncate max-w-48 sm:max-w-none">{{ server.name }}</span>
                <UBadge
                  size="xs"
                  variant="subtle"
                  class="hidden sm:inline-flex"
                >
                  {{ formatMcpTransport(server.transport) }}
                </UBadge>
                <UBadge
                  v-if="server.org_id"
                  color="warning"
                  variant="subtle"
                  size="xs"
                  class="hidden sm:inline-flex"
                >
                  Organization
                </UBadge>
                <UBadge
                  v-if="!server.is_active"
                  color="error"
                  variant="subtle"
                  size="xs"
                >
                  Inactive
                </UBadge>
              </template>
            </div>
          </template>

          <template #right>
            <UButton
              v-if="server?.can_manage"
              icon="i-lucide-trash-2"
              color="error"
              variant="ghost"
              size="xs"
              @click="deleteTarget = server"
            />
          </template>
        </UDashboardNavbar>
      </template>

      <template #body>
        <!-- Loading -->
        <div
          v-if="isLoading"
          class="space-y-4"
        >
          <div class="flex gap-2">
            <USkeleton
              v-for="i in 3"
              :key="i"
              class="h-8 w-28 rounded-lg"
            />
          </div>
          <USkeleton class="h-96 rounded-lg" />
        </div>

        <!-- Error -->
        <UEmpty
          v-else-if="isError"
          icon="i-lucide-server-off"
          title="Server not found"
          description="This MCP server may have been deleted or you don't have access to it."
          :actions="[
            { label: 'Back to Servers', to: '/mcp-servers', icon: 'i-lucide-arrow-left', color: 'neutral' as const, variant: 'outline' as const }
          ]"
        />

        <template v-else-if="server">
          <!-- Server URL info -->
          <div class="mb-5 flex items-center gap-2 text-xs text-muted truncate">
            <UIcon
              name="i-lucide-link"
              class="w-3.5 h-3.5 shrink-0"
            />
            {{ server.url }}
          </div>

          <!-- Tabs -->
          <div class="flex gap-2 mb-6 border-b border-default pb-3">
            <UButton
              v-for="tab in tabs"
              :key="tab.value"
              :icon="tab.icon"
              :variant="activeTab === tab.value ? 'soft' : 'ghost'"
              :color="activeTab === tab.value ? 'primary' : 'neutral'"
              size="sm"
              @click="activeTab = tab.value"
            >
              {{ tab.label }}
            </UButton>
          </div>

          <!-- Configuration tab -->
          <div
            v-show="activeTab === 'configuration'"
            class="max-w-2xl space-y-4"
          >
            <UAlert
              v-if="!server.can_manage"
              icon="i-lucide-lock"
              color="neutral"
              variant="subtle"
              title="View only"
              description="This is the organization's MCP server: its agents use it, and only its owner or an admin can change it."
              data-testid="mcp-view-only"
            />
            <fieldset
              :disabled="!server.can_manage"
              class="contents"
            >
              <McpServerForm
                :initial="server"
                :loading="updateServer.isPending.value"
                is-edit
                @submit="onUpdate"
              />
            </fieldset>
          </div>

          <!-- Tools tab -->
          <div
            v-show="activeTab === 'tools'"
            class="max-w-2xl"
          >
            <fieldset
              :disabled="!server.can_manage"
              class="contents"
            >
              <McpServerToolsTab
                :tools="tools"
                :server-id="server.id"
                :last-error="server.last_error"
                :discover-loading="discoverTools.isPending.value"
                @discover="onDiscover"
              />
            </fieldset>
          </div>

          <!-- Test tab -->
          <div
            v-show="activeTab === 'test'"
            class="max-w-2xl"
          >
            <McpServerTestPanel
              :test-result="testResult"
              :loading="testServer.isPending.value"
              @test="onTest"
            />
          </div>
        </template>
      </template>
    </UDashboardPanel>

    <CommonConfirmModal
      :open="!!deleteTarget"
      title="Delete MCP Server"
      :description="`Are you sure you want to delete ${deleteTarget?.name}? All discovered tools from this server will be removed from your agents.`"
      confirm-label="Delete"
      :loading="deleteServer.isPending.value"
      @close="deleteTarget = null"
      @confirm="confirmDelete"
    />
  </div>
</template>
