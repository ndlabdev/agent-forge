<script setup lang="ts">
import type { CustomToolOut, CustomToolTestResponse } from '~/types/custom-tool'
import { getErrorCode, getErrorMessage } from '~/utils/error'
import { MCP_RISK } from '~/utils/mcp'
import { paramsFromSchema } from '~/utils/customTool'

definePageMeta({ middleware: 'auth' })

// docs/CUSTOM_TOOLS_PLAN.md CT2 — tabs like the MCP server and prompt pages.
const route = useRoute()
const id = computed(() => route.params.id as string)
const toast = useToast()
const { org } = useOrgRole()

const { data, isLoading, isError, refetch } = useCustomToolQuery(id)
const tool = computed(() => data.value?.data ?? null)
const canManage = computed(() => !!tool.value?.can_manage)
const params = computed(() => paramsFromSchema(tool.value?.input_schema))
const risk = computed(() => MCP_RISK[tool.value?.risk ?? 'read_only'])

const activeTab = useTabHash(new Set(['overview', 'edit', 'test', 'usage', 'settings']), 'overview')
const tabs = computed(() => [
  { label: 'Overview', value: 'overview' },
  ...(canManage.value ? [{ label: 'Edit', value: 'edit' }, { label: 'Test', value: 'test' }] : []),
  { label: `Usage (${tool.value?.used_by ?? 0})`, value: 'usage' },
  { label: 'Settings', value: 'settings' }
])

// Editing and testing are its managers' (backend api/v1/custom_tools.py).
watch([activeTab, () => tool.value?.can_manage], ([tab, manages]) => {
  if (tool.value && !manages && (tab === 'edit' || tab === 'test')) activeTab.value = 'overview'
})

const confirmingDelete = ref(false)
const usageQ = useCustomToolUsageQuery(id, () => activeTab.value === 'usage' || confirmingDelete.value)
const usage = computed(() => usageQ.data.value?.data ?? null)

// ── Test (saved) ─────────────────────────────────────────
const test = useTestCustomToolMutation(id)
const testResult = ref<CustomToolTestResponse | null>(null)
async function runTest(args: Record<string, unknown>) {
  testResult.value = null
  try {
    testResult.value = (await test.mutateAsync(args)).data
  } catch (err: unknown) {
    toast.add({ title: 'Couldn\'t test it', description: getErrorMessage(err, ''), color: 'error' })
  }
}

function onSaved(_saved: CustomToolOut) {
  refetch()
  activeTab.value = 'overview'
}

// ── Delete ───────────────────────────────────────────────
const remove = useDeleteCustomToolMutation()
const usedBy = computed(() => tool.value?.used_by ?? 0)
const deleteText = computed(() => {
  if (!usedBy.value) return 'No agent uses it. Deleting it can\'t be undone.'
  const names = usage.value?.agents.map(a => a.name) ?? []
  const shown = names.slice(0, 5).join(', ')
  const more = usedBy.value - Math.min(names.length, 5)
  return `${usedBy.value} agent${usedBy.value === 1 ? ' uses' : 's use'} it${shown ? ` (${shown}${more > 0 ? ` and ${more} more` : ''})` : ''}. `
    + 'Deleting it takes it out of them — each change is kept in the agent\'s History, and their managers are told.'
})
async function deleteTool() {
  try {
    await remove.mutateAsync({ id: id.value, detach: usedBy.value > 0 })
    toast.add({ title: `${tool.value?.display_name ?? 'Tool'} deleted`, color: 'success' })
    confirmingDelete.value = false
    await navigateTo('/custom-tools')
  } catch (err: unknown) {
    if (getErrorCode(err) === 'CUSTOM_TOOL_IN_USE') {
      await Promise.all([refetch(), usageQ.refetch()])
      return
    }
    toast.add({ title: 'Couldn\'t delete it', description: getErrorMessage(err, ''), color: 'error' })
  }
}
function askDelete() {
  confirmingDelete.value = true
}
const ms = (v: number | null | undefined) => v == null ? '—' : v < 1000 ? `${v} ms` : `${(v / 1000).toFixed(1)} s`
</script>

<template>
  <UDashboardPanel id="custom-tool-detail">
    <template #header>
      <UDashboardNavbar :title="tool?.display_name ?? 'Custom tool'">
        <template #leading>
          <UDashboardSidebarCollapse />
        </template>
      </UDashboardNavbar>
    </template>

    <template #body>
      <div class="primary-aa space-y-5">
        <UButton
          to="/custom-tools"
          icon="i-lucide-arrow-left"
          color="neutral"
          variant="ghost"
          size="sm"
          label="Custom Tools"
          class="-ml-2"
        />

        <div
          v-if="isLoading"
          class="space-y-3"
          aria-busy="true"
        >
          <USkeleton class="h-10 w-72 rounded-lg" />
          <USkeleton class="h-64 rounded-2xl" />
        </div>

        <UEmpty
          v-else-if="isError || !tool"
          icon="i-lucide-wrench"
          title="Tool not found"
          description="It may have been deleted, or you can't see it."
          :actions="[{ label: 'Try again', color: 'neutral', variant: 'outline', onClick: () => { refetch() } }, { label: 'Custom Tools', to: '/custom-tools' }]"
        />

        <template v-else>
          <div class="space-y-1">
            <div class="flex flex-wrap items-center gap-3">
              <h1 class="text-xl font-semibold wrap-break-word min-w-0">
                {{ tool.display_name }}
              </h1>
              <UBadge
                :color="risk.color"
                variant="outline"
                size="md"
              >
                {{ risk.label }}
              </UBadge>
            </div>
            <p class="text-sm text-toned">
              <span class="font-mono">{{ tool.name }}</span> · {{ tool.org_id ? (org?.name ?? 'Organization') : 'Yours' }} · changed {{ formatTimeAgo(tool.updated_at) }}
            </p>
          </div>

          <UAlert
            v-if="!canManage"
            icon="i-lucide-lock"
            color="neutral"
            variant="subtle"
            title="View only"
            description="This is the organization's tool: its agents use it. Only the organization's owner and admins change or test it."
            data-testid="tool-view-only"
          />

          <UTabs
            v-model="activeTab"
            :items="tabs"
            :content="false"
            variant="link"
            class="w-full"
          />

          <!-- Overview -->
          <div
            v-if="activeTab === 'overview'"
            class="grid grid-cols-1 lg:grid-cols-2 gap-4"
          >
            <section class="rounded-2xl border border-default p-4 space-y-3">
              <h2 class="text-sm font-semibold">
                What it does
              </h2>
              <p class="text-sm whitespace-pre-wrap wrap-break-word">
                {{ tool.description }}
              </p>
              <p class="text-xs font-mono break-all rounded-md bg-elevated/50 p-2">
                {{ tool.http_method }} {{ tool.url_template }}
              </p>
              <ul class="text-sm text-toned space-y-0.5">
                <li>{{ tool.ask_before ? 'Agents ask before running it' : 'Agents run it without asking' }}</li>
                <li>{{ tool.has_auth ? `Signs in (${tool.auth_type === 'api_key' ? 'API key' : tool.auth_type})` : 'No sign-in' }} · waits up to {{ tool.timeout_seconds }} s</li>
                <li>{{ tool.used_by ? `Used by ${tool.used_by} agent${tool.used_by === 1 ? '' : 's'}` : 'No agent uses it yet — add it from an agent\'s Configuration → Tools' }}</li>
              </ul>
            </section>
            <section class="rounded-2xl border border-default p-4 space-y-2">
              <h2 class="text-sm font-semibold">
                Parameters
              </h2>
              <McpServerToolParams :schema="tool.input_schema" />
            </section>
          </div>

          <!-- Edit -->
          <CustomToolEditor
            v-else-if="activeTab === 'edit' && canManage"
            :key="tool.updated_at"
            :initial="tool"
            @saved="onSaved"
          />

          <!-- Test -->
          <section
            v-else-if="activeTab === 'test' && canManage"
            class="max-w-2xl rounded-2xl border border-default p-4 sm:p-5 space-y-3"
          >
            <p class="text-sm text-toned">
              Runs it as one of its agents would — its secrets included. Secrets and credentials are masked in what comes back.
            </p>
            <CustomToolRunner
              :params="params"
              :initial="tool.test_payload"
              :loading="test.isPending.value"
              :result="testResult"
              label="Run test"
              @run="runTest"
            />
          </section>

          <!-- Usage -->
          <section
            v-else-if="activeTab === 'usage'"
            class="space-y-4"
            data-testid="tool-usage"
          >
            <div
              v-if="usageQ.isLoading.value && !usage"
              aria-busy="true"
            >
              <USkeleton class="h-32 rounded-2xl" />
            </div>
            <template v-else-if="usage">
              <div class="grid grid-cols-3 gap-3 max-w-xl">
                <div
                  v-for="stat in [{ label: 'Calls', value: usage.calls }, { label: 'Failed', value: usage.errors }, { label: 'Typical time', value: ms(usage.median_ms) }]"
                  :key="stat.label"
                  class="rounded-xl border border-default p-3"
                >
                  <p class="text-xs text-toned">
                    {{ stat.label }}
                  </p>
                  <p class="text-lg font-semibold tabular-nums">
                    {{ stat.value }}
                  </p>
                </div>
              </div>
              <p class="text-xs text-toned">
                Last {{ usage.days }} days, from its agents' runs.
              </p>
              <p
                v-if="!usage.agents.length && !usage.others"
                class="text-sm text-toned"
              >
                No agent uses it yet. Add it from an agent's Configuration → Tools.
              </p>
              <ul
                v-else
                class="divide-y divide-default rounded-xl border border-default max-w-2xl"
              >
                <li
                  v-for="a in usage.agents"
                  :key="a.id"
                  class="p-3 flex flex-wrap items-center gap-3"
                >
                  <NuxtLink
                    :to="`/agents/${a.id}`"
                    class="text-sm font-medium underline-offset-2 hover:underline"
                  >
                    {{ a.name }}
                  </NuxtLink>
                  <span class="text-xs text-toned">{{ a.asks_before ? 'asks before running it' : 'runs it without asking' }}</span>
                </li>
                <li
                  v-if="usage.others"
                  class="p-3 text-sm text-toned"
                >
                  and {{ usage.others }} other agent{{ usage.others === 1 ? '' : 's' }} you don't have access to
                </li>
              </ul>
            </template>
          </section>

          <!-- Settings -->
          <div
            v-else
            class="space-y-5 max-w-2xl"
          >
            <p class="text-sm">
              <span class="text-toned">Whose:</span> {{ tool.org_id ? `${org?.name ?? 'The organization'} — its agents use it; its owner and admins manage it` : 'Yours — your agents use it' }}
            </p>
            <section
              v-if="canManage"
              class="rounded-2xl border border-error/40 p-4 sm:p-5 space-y-2"
            >
              <h2 class="text-sm font-semibold">
                Delete this tool
              </h2>
              <p class="text-sm text-toned">
                {{ usedBy ? `${usedBy} agent${usedBy === 1 ? ' uses' : 's use'} it: deleting it takes it out of those agents (kept in each agent's History).` : 'No agent uses it.' }}
              </p>
              <UButton
                label="Delete tool"
                color="error"
                variant="outline"
                icon="i-lucide-trash-2"
                @click="askDelete"
              />
            </section>
          </div>
        </template>
      </div>

      <CommonConfirmModal
        :open="confirmingDelete"
        :title="`Delete ${tool?.display_name ?? 'this tool'}?`"
        :description="deleteText"
        :confirm-label="usedBy ? `Remove it from ${usedBy} agent${usedBy === 1 ? '' : 's'} and delete` : 'Delete tool'"
        :loading="remove.isPending.value"
        @close="confirmingDelete = false"
        @confirm="deleteTool"
      />
    </template>
  </UDashboardPanel>
</template>
