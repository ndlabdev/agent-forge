<script setup lang="ts">
import type { McpServerUpdate } from '~/types/mcp-server'
import {
  useMcpServerQuery,
  useUpdateMcpServerMutation,
  useDiscoverMcpToolsMutation,
  useTestMcpServerMutation
} from '~/queries/useMcpServers'

definePageMeta({ middleware: 'auth' })

const route = useRoute()
const id = computed(() => route.params.id as string)

const toast = useToast()
const { data: serverData, isLoading } = useMcpServerQuery(id)
const updateServer = useUpdateMcpServerMutation(id)
const discoverTools = useDiscoverMcpToolsMutation(id)
const testServer = useTestMcpServerMutation(id)

const server = computed(() => serverData.value?.data ?? null)
const tools = computed(() => server.value?.tools ?? [])

const activeTab = ref('configuration')
const tabs = [
  { label: 'Configuration', value: 'configuration', icon: 'i-lucide-settings' },
  { label: 'Tools', value: 'tools', icon: 'i-lucide-wrench' },
  { label: 'Test', value: 'test', icon: 'i-lucide-play' }
]

interface TestResultData {
  connected: boolean
  error?: string
  tools_count?: number
  tool_names?: string[]
}

const testResult = ref<TestResultData | null>(null)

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
</script>

<template>
  <UDashboardPanel id="mcp-server-detail">
    <template #header>
      <UDashboardNavbar :title="server?.name ?? 'MCP Server'">
        <template #leading>
          <UDashboardSidebarCollapse />
        </template>
        <template #right>
          <div class="flex items-center gap-2">
            <UBadge
              v-if="server?.transport"
              size="sm"
              variant="subtle"
            >
              {{ server.transport === 'sse' ? 'SSE' : 'Streamable HTTP' }}
            </UBadge>
            <UBadge
              v-if="server?.org_id"
              size="sm"
              color="warning"
              variant="subtle"
            >
              Organization
            </UBadge>
          </div>
        </template>
      </UDashboardNavbar>
    </template>

    <template #body>
      <!-- Loading -->
      <div
        v-if="isLoading"
        class="space-y-4"
      >
        <USkeleton class="h-10 w-64 rounded-lg" />
        <USkeleton class="h-96 rounded-lg" />
      </div>

      <template v-else-if="server">
        <!-- Tabs -->
        <div class="flex gap-2 mb-6">
          <UButton
            v-for="tab in tabs"
            :key="tab.value"
            :icon="tab.icon"
            :variant="activeTab === tab.value ? 'solid' : 'ghost'"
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
          <div class="flex items-center justify-between mb-4">
            <div>
              <h3 class="text-sm font-semibold">
                Discovered Tools
              </h3>
              <p class="text-xs text-muted mt-0.5">
                {{ tools.length }} tool{{ tools.length !== 1 ? 's' : '' }} available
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
            class="mb-4 p-3 rounded-lg border border-error-200 dark:border-error-800 bg-error-50 dark:bg-error-950"
          >
            <p class="text-xs font-medium text-error-600 dark:text-error-400">
              Last discovery error
            </p>
            <p class="text-xs text-muted mt-1 font-mono">
              {{ server.last_error }}
            </p>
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
          <div class="space-y-4">
            <p class="text-sm text-muted">
              Test connectivity to the MCP server and verify it responds correctly.
            </p>

            <UButton
              icon="i-lucide-zap"
              :loading="testServer.isPending.value"
              @click="onTest"
            >
              Test Connection
            </UButton>

            <div
              v-if="testResult"
              class="p-4 rounded-lg border border-default bg-elevated space-y-3"
            >
              <div class="flex items-center gap-2">
                <UIcon
                  :name="testResult.connected ? 'i-lucide-check-circle' : 'i-lucide-x-circle'"
                  :class="testResult.connected ? 'text-success' : 'text-error'"
                  class="w-5 h-5"
                />
                <span class="text-sm font-medium">
                  {{ testResult.connected ? 'Connected successfully' : 'Connection failed' }}
                </span>
              </div>

              <div v-if="testResult.error">
                <p class="text-xs text-error-600 dark:text-error-400 font-mono">
                  {{ testResult.error }}
                </p>
              </div>

              <template v-if="testResult.connected && testResult.tool_names">
                <p class="text-xs text-muted">
                  {{ testResult.tools_count }} tools available:
                </p>
                <div class="flex flex-wrap gap-1">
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
      </template>
    </template>
  </UDashboardPanel>
</template>
