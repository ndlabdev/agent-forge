<script setup lang="ts">
import type { McpDiscoverResponse, McpTestResponse } from '~/types/mcp-server'
import { getErrorCode, getErrorMessage } from '~/utils/error'
import { authConfigOf, emptyAuth, headerProblem, headersOf, MCP_STATUS, mcpStatusLine, mcpStatusOf, type HeaderRow, type McpAuthState } from '~/utils/mcp'

definePageMeta({ middleware: 'auth' })

// docs/MCP_SERVERS_PLAN.md §8.4
const route = useRoute()
const id = computed(() => route.params.id as string)
const toast = useToast()
const { org } = useOrgRole()

const { data, isLoading, isError, refetch } = useMcpServerQuery(id)
const server = computed(() => data.value?.data ?? null)
const tools = computed(() => server.value?.tools ?? [])
const canManage = computed(() => !!server.value?.can_manage)
const status = computed(() => server.value ? mcpStatusOf(server.value) : 'not_checked')

const activeTab = useTabHash(new Set(['overview', 'tools', 'connection', 'usage', 'settings']), 'overview')
const tabs = computed(() => [
  { label: 'Overview', value: 'overview' },
  { label: `Tools (${server.value?.tools_total ?? tools.value.length})`, value: 'tools' },
  { label: 'Connection', value: 'connection' },
  { label: `Usage (${server.value?.used_by ?? 0})`, value: 'usage' },
  { label: 'Settings', value: 'settings' }
])
// Who uses it: for the Usage tab, the Tools tab's counts, and what deleting it takes.
const confirmingDelete = ref(false)
const usageQ = useMcpUsageQuery(id, () => ['usage', 'tools'].includes(activeTab.value) || confirmingDelete.value)
const usage = computed(() => usageQ.data.value?.data ?? null)

// ── Check now (discover) ───────────────────────────────────
const discover = useDiscoverMcpToolsMutation(id)
const lastCheck = ref<McpDiscoverResponse | null>(null)
async function checkNow() {
  try {
    const res = await discover.mutateAsync()
    lastCheck.value = res.data
    const r = res.data
    if (r.errors.length) {
      toast.add({ title: 'The check failed', description: r.errors[0], color: 'error' })
    } else {
      const parts = [`${r.tools_found} tool${r.tools_found === 1 ? '' : 's'}`]
      if (r.tools_added) parts.push(`${r.tools_added} new (off)`)
      if (r.tools_removed) parts.push(`${r.tools_removed} gone`)
      if (r.tools_changed?.length) parts.push(`${r.tools_changed.length} changed — held back`)
      toast.add({ title: 'Checked', description: parts.join(' · '), color: r.tools_changed?.length ? 'warning' : 'success' })
    }
  } catch (err: unknown) {
    toast.add({ title: 'Couldn\'t check it', description: getErrorMessage(err, ''), color: 'error' })
  }
}

const nextStep = computed(() => {
  const s = server.value
  if (!s) return null
  if (status.value === 'needs_sign_in') return { text: 'Sign in so its agents can use its tools.', label: null, tab: null, signIn: true }
  if (status.value === 'tools_changed') return { text: 'Review the changed tools: they\'re off until you do.', label: 'Review', tab: 'tools' }
  if (status.value === 'error') return { text: 'Its last check failed. Check the connection, then check it again.', label: 'Connection', tab: 'connection' }
  if (status.value === 'not_checked') return { text: 'Check it to see its tools.', label: null, tab: null }
  if (!s.tool_count && s.tools_new) return { text: 'Turn on the tools your agents need.', label: 'Choose tools', tab: 'tools' }
  return null
})

// ── Connection ─────────────────────────────────────────────
const url = ref('')
const auth = ref<McpAuthState>(emptyAuth())
const headerRows = ref<HeaderRow[]>([])
const keepHeaders = ref<string[]>([])
function resetConnection() {
  const s = server.value
  if (!s) return
  url.value = s.url
  auth.value = emptyAuth((s.auth_type as McpAuthState['type']) || 'none')
  headerRows.value = []
  keepHeaders.value = [...(s.header_names ?? [])]
}
// The form follows the saved server — unless it is being edited (a check
// finishing mid-edit changes the server too), or it was just saved.
const justSaved = ref(false)

// ── OAuth sign-in (docs/MCP_SERVERS_PLAN.md §7.4) ──────────
const startSignIn = useStartMcpOAuthMutation()
const signOut = useMcpSignOutMutation(id)
async function signIn() {
  try {
    const res = await startSignIn.mutateAsync(id.value)
    window.location.assign(res.data.authorization_url)
  } catch (err: unknown) {
    toast.add({ title: 'Couldn\'t start signing in', description: getErrorMessage(err, ''), color: 'error' })
  }
}
async function doSignOut() {
  try {
    await signOut.mutateAsync()
    toast.add({ title: 'Signed out', description: 'Its agents can\'t use its tools until someone signs in again.', color: 'success' })
  } catch (err: unknown) {
    toast.add({ title: 'Couldn\'t sign out', description: getErrorMessage(err, ''), color: 'error' })
  }
}
const scope = computed(() => server.value?.org_id ? 'org' as const : 'personal' as const)

const savedAuthType = computed(() => (server.value?.auth_type || 'none') as McpAuthState['type'])
const authEntered = computed(() => authConfigOf(auth.value))
const connectionDirty = computed(() => {
  const s = server.value
  if (!s) return false
  return url.value.trim() !== s.url || auth.value.type !== savedAuthType.value || !!authEntered.value
    || headerRows.value.some(r => r.name.trim()) || keepHeaders.value.length !== (s.header_names ?? []).length
})
const connectionProblem = computed(() => {
  if (!/^https?:\/\/[^\s/]+/.test(url.value.trim())) return 'Start the URL with https:// and the server\'s address'
  if (!['none', 'oauth'].includes(auth.value.type) && auth.value.type !== savedAuthType.value && !authEntered.value) return 'Enter the new sign-in\'s token or key'
  if (headerRows.value.some(r => headerProblem(r))) return 'Fix the headers first'
  return null
})

let filled = false
watch(() => server.value?.updated_at, () => {
  if (!server.value) return
  if (!filled || justSaved.value || !connectionDirty.value) {
    resetConnection()
    filled = true
    justSaved.value = false
  }
}, { immediate: true })

const update = useUpdateMcpServerMutation(id)
async function saveConnection() {
  const s = server.value
  if (!s || connectionProblem.value) return
  try {
    await update.mutateAsync({
      ...(url.value.trim() !== s.url ? { url: url.value.trim() } : {}),
      auth_type: auth.value.type === 'none' ? null : auth.value.type,
      ...(authEntered.value ? { auth_config: authEntered.value } : {}),
      headers: headersOf(headerRows.value),
      headers_keep: keepHeaders.value.filter(n => !headerRows.value.some(r => r.name.trim().toLowerCase() === n.toLowerCase()))
    })
    justSaved.value = true
    if (auth.value.type === 'oauth' && (savedAuthType.value !== 'oauth' || url.value.trim() !== s.url)) {
      // A new sign-in is needed: its page next.
      await signIn()
      return
    }
    toast.add({ title: 'Connection saved — checking it', color: 'success' })
    await checkNow()
  } catch (err: unknown) {
    toast.add({ title: 'Couldn\'t save it', description: getErrorMessage(err, ''), color: 'error' })
  }
}

const test = useTestMcpServerMutation(id)
const testResult = ref<McpTestResponse | null>(null)
async function runTest() {
  testResult.value = null
  try {
    testResult.value = (await test.mutateAsync()).data
  } catch (err: unknown) {
    toast.add({ title: 'Couldn\'t test it', description: getErrorMessage(err, ''), color: 'error' })
  }
}

// ── Settings ───────────────────────────────────────────────
const name = ref('')
watch(() => server.value?.name, v => name.value = v ?? '', { immediate: true })
const nameError = ref<string | null>(null)
async function saveName() {
  nameError.value = null
  const n = name.value.trim()
  if (n.length < 2 || n.length > 100) {
    nameError.value = 'Give it a name (2–100 characters)'
    return
  }
  try {
    await update.mutateAsync({ name: n })
    toast.add({ title: 'Renamed', description: 'Its tools keep working in your agents.', color: 'success' })
  } catch (err: unknown) {
    if (getErrorCode(err) === 'NAME_EXISTS') nameError.value = getErrorMessage(err, '')
    else toast.add({ title: 'Couldn\'t rename it', description: getErrorMessage(err, ''), color: 'error' })
  }
}

const remove = useDeleteMcpServerMutation()
const usedBy = computed(() => server.value?.used_by ?? 0)
const deleteText = computed(() => {
  if (!usedBy.value) return 'No agent uses its tools. Deleting it can\'t be undone.'
  const names = usage.value?.agents.map(a => a.name) ?? []
  const shown = names.slice(0, 5).join(', ')
  const more = usedBy.value - Math.min(names.length, 5)
  return `${usedBy.value} agent${usedBy.value === 1 ? ' uses' : 's use'} its tools${shown ? ` (${shown}${more > 0 ? ` and ${more} more` : ''})` : ''}. `
    + 'Deleting it takes its tools out of them — each change is kept in the agent\'s History, and their managers are told.'
})
async function deleteServer() {
  try {
    await remove.mutateAsync({ id: id.value, detach: usedBy.value > 0 })
    toast.add({ title: `${server.value?.name ?? 'Server'} deleted`, description: usedBy.value ? `Its tools were taken out of ${usedBy.value} agent${usedBy.value === 1 ? '' : 's'}.` : undefined, color: 'success' })
    confirmingDelete.value = false
    await navigateTo('/mcp-servers')
  } catch (err: unknown) {
    if (getErrorCode(err) === 'MCP_SERVER_IN_USE') {
      // An agent started using it meanwhile: say who, and ask again.
      await Promise.all([refetch(), usageQ.refetch()])
      return
    }
    toast.add({ title: 'Couldn\'t delete it', description: getErrorMessage(err, ''), color: 'error' })
  }
}

function askDelete() {
  confirmingDelete.value = true
}
const menu = [[{ label: 'Delete server', icon: 'i-lucide-trash-2', color: 'error' as const, onSelect: askDelete }]]
</script>

<template>
  <UDashboardPanel id="mcp-server-detail">
    <template #header>
      <UDashboardNavbar :title="server?.name ?? 'MCP server'">
        <template #leading>
          <UDashboardSidebarCollapse />
        </template>
        <template #right>
          <UButton
            v-if="canManage"
            icon="i-lucide-refresh-cw"
            label="Check now"
            size="sm"
            color="neutral"
            variant="outline"
            :loading="discover.isPending.value"
            @click="checkNow"
          />
          <UDropdownMenu
            v-if="canManage"
            :items="menu"
          >
            <UButton
              icon="i-lucide-ellipsis"
              size="sm"
              color="neutral"
              variant="ghost"
              aria-label="More actions"
            />
          </UDropdownMenu>
        </template>
      </UDashboardNavbar>
    </template>

    <template #body>
      <div class="primary-aa max-w-4xl space-y-5">
        <UButton
          to="/mcp-servers"
          icon="i-lucide-arrow-left"
          color="neutral"
          variant="ghost"
          size="sm"
          label="MCP Servers"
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
          v-else-if="isError || !server"
          icon="i-lucide-server-off"
          title="Server not found"
          description="It may have been deleted, or you can't see it."
          :actions="[{ label: 'Try again', color: 'neutral', variant: 'outline', onClick: () => { refetch() } }, { label: 'MCP Servers', to: '/mcp-servers' }]"
        />

        <template v-else>
          <div class="space-y-1">
            <div class="flex flex-wrap items-center gap-3">
              <h1 class="text-xl font-semibold wrap-break-word min-w-0">
                {{ server.name }}
              </h1>
              <McpServerStatusPill :status="status" />
            </div>
            <p class="text-sm text-toned">
              {{ server.org_id ? (org?.name ?? 'Organization') : 'Yours' }}<template v-if="server.protocol_version">
                · protocol {{ server.protocol_version }}
              </template><template v-if="server.last_discovered_at">
                · checked {{ formatTimeAgo(server.last_discovered_at) }}
              </template>
            </p>
          </div>

          <UAlert
            v-if="!canManage"
            icon="i-lucide-lock"
            color="neutral"
            variant="subtle"
            title="View only"
            description="This is the organization's MCP server: its agents use it. Only the organization's owner and admins change it."
            data-testid="mcp-view-only"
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
            class="space-y-4"
          >
            <section
              class="rounded-2xl border p-4 space-y-3"
              :class="status === 'error' ? 'border-error/40 bg-error/5' : status === 'tools_changed' || status === 'needs_sign_in' ? 'border-warning/50 bg-warning/5' : 'border-default'"
              aria-labelledby="mcp-status-title"
            >
              <h2
                id="mcp-status-title"
                class="text-sm font-semibold"
              >
                {{ MCP_STATUS[status].label }}
              </h2>
              <p class="text-sm wrap-break-word">
                {{ mcpStatusLine(server) }}
              </p>
              <div
                v-if="nextStep && canManage"
                class="flex flex-wrap items-center gap-3"
              >
                <span class="text-sm text-toned">{{ nextStep.text }}</span>
                <UButton
                  v-if="nextStep.signIn"
                  size="sm"
                  label="Sign in"
                  icon="i-lucide-log-in"
                  :loading="startSignIn.isPending.value"
                  @click="signIn"
                />
                <UButton
                  v-else-if="nextStep.tab"
                  size="sm"
                  :label="nextStep.label!"
                  trailing-icon="i-lucide-arrow-right"
                  @click="activeTab = nextStep.tab!"
                />
                <UButton
                  v-else
                  size="sm"
                  label="Check now"
                  :loading="discover.isPending.value"
                  @click="checkNow"
                />
              </div>
            </section>

            <div class="grid grid-cols-1 md:grid-cols-2 gap-4">
              <section class="rounded-2xl border border-default p-4 space-y-2">
                <h2 class="text-sm font-semibold">
                  Connection
                </h2>
                <dl class="text-sm space-y-1.5">
                  <div>
                    <dt class="text-toned text-xs">
                      URL
                    </dt>
                    <dd class="font-mono text-xs break-all">
                      {{ server.url }}
                    </dd>
                  </div>
                  <div>
                    <dt class="text-toned text-xs">
                      Speaks
                    </dt>
                    <dd>
                      {{ formatMcpTransport(server.transport) }}<template v-if="server.protocol_version">
                        , protocol {{ server.protocol_version }}
                      </template>
                    </dd>
                  </div>
                  <div>
                    <dt class="text-toned text-xs">
                      Sign-in
                    </dt>
                    <dd>
                      {{ server.has_auth ? ({ bearer: 'Bearer token', api_key: 'API key header', basic: 'Username and password' }[server.auth_type ?? ''] ?? 'Yes') : 'None' }}<template v-if="server.header_names?.length">
                        · {{ server.header_names.length }} extra header{{ server.header_names.length === 1 ? '' : 's' }}
                      </template>
                    </dd>
                  </div>
                </dl>
              </section>
              <section class="rounded-2xl border border-default p-4 space-y-2">
                <h2 class="text-sm font-semibold">
                  Tools
                </h2>
                <p class="text-sm tabular-nums">
                  {{ server.tool_count }} of {{ server.tools_total ?? 0 }} on
                </p>
                <ul class="text-sm text-toned space-y-0.5">
                  <li v-if="server.tools_asking">
                    {{ server.tools_asking }} ask{{ server.tools_asking === 1 ? 's' : '' }} before running
                  </li>
                  <li v-if="server.tools_new">
                    {{ server.tools_new }} new — off until turned on
                  </li>
                  <li v-if="server.tools_changed">
                    {{ server.tools_changed }} changed — held back
                  </li>
                </ul>
                <UButton
                  size="xs"
                  color="neutral"
                  variant="outline"
                  label="See tools"
                  @click="activeTab = 'tools'"
                />
              </section>
            </div>
          </div>

          <!-- Tools -->
          <McpServerToolTable
            v-else-if="activeTab === 'tools'"
            :tools="tools"
            :server-id="server.id"
            :can-manage="canManage"
            :usage="usage?.tools"
          />

          <!-- Connection -->
          <div
            v-else-if="activeTab === 'connection'"
            class="space-y-5"
          >
            <UAlert
              v-if="server.last_error"
              color="error"
              variant="subtle"
              icon="i-lucide-circle-x"
              title="Its last check failed"
              :description="server.last_error"
            />
            <fieldset
              :disabled="!canManage"
              class="rounded-2xl border border-default p-4 sm:p-5 space-y-4"
            >
              <legend class="sr-only">
                Connection
              </legend>
              <UFormField
                label="URL"
                name="url"
                help="Changing it checks the server again."
              >
                <UInput
                  v-model="url"
                  class="w-full"
                  autocomplete="off"
                />
              </UFormField>
              <McpServerAuthFields
                v-model="auth"
                :saved="server.has_auth && auth.type === savedAuthType"
                :scope="scope"
                :saved-secret="server.secret_refs?.auth"
              />
              <div
                v-if="savedAuthType === 'oauth' && auth.type === 'oauth'"
                class="rounded-xl bg-elevated/50 p-3 flex flex-wrap items-center gap-3"
                data-testid="mcp-oauth-state"
              >
                <p class="text-sm flex-1 min-w-48">
                  <template v-if="!server.needs_sign_in && server.oauth_signed_in_at">
                    Signed in<template v-if="server.oauth_signed_in_by_name">
                      by {{ server.oauth_signed_in_by_name }}
                    </template> {{ formatTimeAgo(server.oauth_signed_in_at) }}. {{ server.org_id ? 'The organization\'s agents act as that account.' : 'Your agents act as that account.' }}
                  </template>
                  <template v-else-if="server.oauth_signed_in_at">
                    Its sign-in stopped working — sign in again.
                  </template>
                  <template v-else>
                    Not signed in yet.
                  </template>
                </p>
                <UButton
                  v-if="canManage"
                  size="sm"
                  icon="i-lucide-log-in"
                  :label="server.oauth_signed_in_at ? 'Sign in again' : 'Sign in'"
                  :loading="startSignIn.isPending.value"
                  @click="signIn"
                />
                <UButton
                  v-if="canManage && server.oauth_signed_in_at && !server.needs_sign_in"
                  size="sm"
                  color="neutral"
                  variant="outline"
                  label="Sign out"
                  :loading="signOut.isPending.value"
                  @click="doSignOut"
                />
              </div>
              <McpServerHeaderRows
                v-model="headerRows"
                v-model:keep="keepHeaders"
                :saved="server.header_names"
                :scope="scope"
                :refs="server.secret_refs"
              />
              <div
                v-if="canManage"
                class="flex flex-wrap items-center justify-end gap-2"
              >
                <span
                  v-if="connectionDirty && connectionProblem"
                  class="text-sm text-error-700 dark:text-error-300"
                >{{ connectionProblem }}</span>
                <UButton
                  v-if="connectionDirty"
                  label="Undo changes"
                  color="neutral"
                  variant="ghost"
                  @click="resetConnection"
                />
                <UButton
                  label="Save and check"
                  :disabled="!connectionDirty || !!connectionProblem"
                  :loading="update.isPending.value || discover.isPending.value"
                  @click="saveConnection"
                />
              </div>
            </fieldset>
            <section class="space-y-3">
              <div class="flex flex-wrap items-center gap-3">
                <h2 class="text-sm font-semibold">
                  Test the connection
                </h2>
                <UButton
                  size="sm"
                  color="neutral"
                  variant="outline"
                  icon="i-lucide-zap"
                  label="Test"
                  :loading="test.isPending.value"
                  @click="runTest"
                />
              </div>
              <p class="text-xs text-toned">
                Connects with what is saved and lists its tools, without changing anything.
              </p>
              <McpServerProbeResult
                v-if="testResult"
                :result="testResult"
              />
            </section>
          </div>

          <!-- Usage -->
          <McpServerUsagePanel
            v-else-if="activeTab === 'usage'"
            :usage="usage"
            :loading="usageQ.isLoading.value"
          />

          <!-- Settings -->
          <div
            v-else
            class="space-y-5"
          >
            <fieldset
              :disabled="!canManage"
              class="rounded-2xl border border-default p-4 sm:p-5 space-y-3"
            >
              <legend class="sr-only">
                Name
              </legend>
              <UFormField
                label="Name"
                name="name"
                :error="nameError ?? undefined"
                help="Renaming it changes nothing for your agents: its tools keep working."
              >
                <div class="flex flex-wrap gap-2">
                  <UInput
                    v-model="name"
                    maxlength="100"
                    class="w-full sm:w-80"
                  />
                  <UButton
                    v-if="canManage"
                    label="Rename"
                    color="neutral"
                    variant="outline"
                    :disabled="name.trim() === server.name"
                    :loading="update.isPending.value"
                    @click="saveName"
                  />
                </div>
              </UFormField>
              <p class="text-sm">
                <span class="text-toned">Whose:</span> {{ server.org_id ? `${org?.name ?? 'The organization'} — its agents use it; its owner and admins manage it` : 'Yours — your agents use it' }}
              </p>
            </fieldset>
            <section
              v-if="canManage"
              class="rounded-2xl border border-error/40 p-4 sm:p-5 space-y-2"
            >
              <h2 class="text-sm font-semibold">
                Delete this server
              </h2>
              <p class="text-sm text-toned">
                {{ usedBy ? `${usedBy} agent${usedBy === 1 ? ' uses' : 's use'} its tools: deleting it takes them out of those agents (kept in each agent's History).` : 'No agent uses its tools.' }}
              </p>
              <UButton
                label="Delete server"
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
        :title="`Delete ${server?.name ?? 'this server'}?`"
        :description="deleteText"
        :confirm-label="usedBy ? `Remove its tools from ${usedBy} agent${usedBy === 1 ? '' : 's'} and delete` : 'Delete server'"
        :loading="remove.isPending.value"
        @close="confirmingDelete = false"
        @confirm="deleteServer"
      />
    </template>
  </UDashboardPanel>
</template>
