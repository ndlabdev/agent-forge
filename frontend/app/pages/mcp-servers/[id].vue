<script setup lang="ts">
import type { McpServerDetailOut, McpServerUpdate, McpTestResponse } from '~/types/mcp-server'
import {
  useMcpServerQuery,
  useUpdateMcpServerMutation,
  useDeleteMcpServerMutation,
  useDiscoverMcpToolsMutation,
  useTestMcpServerMutation
} from '~/queries/useMcpServers'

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
const enabledToolCount = computed(() => tools.value.filter(t => t.is_enabled).length)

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
              v-if="server"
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
          <div class="mb-5 flex items-center gap-2 text-xs text-muted font-mono truncate">
            <UIcon
              name="i-lucide-link"
              class="w-3.5 h-3.5 shrink-0"
            />
            {{ server.url }}
          </div>

          <!-- Tabs -->
          <div class="flex gap-2 mb-6 border-b border-gray-200 dark:border-gray-800 pb-3">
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
            class="max-w-2xl"
          >
            <McpServerForm
              :initial="server"
              :loading="updateServer.isPending.value"
              is-edit
              @submit="onUpdate"
            />
          </div>

          <!-- Tools tab -->
          <div
            v-show="activeTab === 'tools'"
            class="max-w-2xl"
          >
            <div class="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3 mb-5">
              <div>
                <h3 class="text-sm font-semibold">
                  Discovered Tools
                </h3>
                <p class="text-xs text-muted mt-0.5">
                  {{ enabledToolCount }} of {{ tools.length }} tool{{ tools.length !== 1 ? 's' : '' }} enabled
                </p>
              </div>
              <UButton
                icon="i-lucide-radar"
                :loading="discoverTools.isPending.value"
                size="sm"
                @click="onDiscover"
              >
                Discover Tools
              </UButton>
            </div>

            <!-- Last error -->
            <div
              v-if="server.last_error"
              class="mb-4 flex items-start gap-2.5 p-3 rounded-lg border border-error-200 dark:border-error-800/50 bg-error-50 dark:bg-error-950/50"
            >
              <UIcon
                name="i-lucide-alert-triangle"
                class="w-4 h-4 text-error-500 shrink-0 mt-0.5"
              />
              <div class="min-w-0">
                <p class="text-xs font-medium text-error-700 dark:text-error-300">
                  Last discovery error
                </p>
                <p class="text-xs text-error-600 dark:text-error-400 mt-0.5 font-mono break-all">
                  {{ server.last_error }}
                </p>
              </div>
            </div>

            <McpServerToolList
              :tools="tools"
              :server-id="server.id"
            />
          </div>

          <!-- Test tab -->
          <div
            v-show="activeTab === 'test'"
            class="max-w-2xl"
          >
            <div class="space-y-5">
              <div>
                <h3 class="text-sm font-semibold">
                  Test Connection
                </h3>
                <p class="text-xs text-muted mt-0.5">
                  Verify connectivity to the MCP server and check available tools.
                </p>
              </div>

              <UButton
                icon="i-lucide-zap"
                :loading="testServer.isPending.value"
                @click="onTest"
              >
                Test Connection
              </UButton>

              <!-- Test result -->
              <div
                v-if="testResult"
                class="rounded-lg border overflow-hidden"
                :class="testResult.connected
                  ? 'border-success-200 dark:border-success-800/50'
                  : 'border-error-200 dark:border-error-800/50'"
              >
                <!-- Result header -->
                <div
                  class="flex items-center gap-2.5 px-4 py-3"
                  :class="testResult.connected
                    ? 'bg-success-50 dark:bg-success-950/50'
                    : 'bg-error-50 dark:bg-error-950/50'"
                >
                  <UIcon
                    :name="testResult.connected ? 'i-lucide-check-circle' : 'i-lucide-x-circle'"
                    class="w-5 h-5 shrink-0"
                    :class="testResult.connected ? 'text-success-500' : 'text-error-500'"
                  />
                  <span class="text-sm font-medium">
                    {{ testResult.connected ? 'Connected successfully' : 'Connection failed' }}
                  </span>
                </div>

                <!-- Result body -->
                <div class="px-4 py-3 space-y-3 bg-white dark:bg-gray-900">
                  <p
                    v-if="testResult.error"
                    class="text-xs text-error-600 dark:text-error-400 font-mono break-all"
                  >
                    {{ testResult.error }}
                  </p>

                  <template v-if="testResult.connected && testResult.tool_names">
                    <p class="text-xs text-muted">
                      {{ testResult.tools_count }} tool{{ testResult.tools_count !== 1 ? 's' : '' }} available:
                    </p>
                    <div class="flex flex-wrap gap-1.5">
                      <UBadge
                        v-for="name in testResult.tool_names"
                        :key="name"
                        size="xs"
                        color="neutral"
                        variant="subtle"
                      >
                        {{ name }}
                      </UBadge>
                    </div>
                  </template>
                </div>
              </div>
            </div>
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
