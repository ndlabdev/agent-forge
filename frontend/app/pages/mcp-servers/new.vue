<script setup lang="ts">
import type { McpDirectoryEntry, McpProbeResponse } from '~/types/mcp-server'
import { getErrorMessage, getErrorCode } from '~/utils/error'
import { authConfigOf, emptyAuth, headerProblem, headersOf, type HeaderRow } from '~/utils/mcp'

definePageMeta({ middleware: 'auth' })

// docs/MCP_SERVERS_PLAN.md §8.3: ① where it is → ② connect → ③ choose tools.
const { data: userData } = useUserQuery()
const tierBlocked = computed(() => (userData.value?.data?.tier ?? 'free') === 'free')
const { org, isManager } = useOrgRole()
const toast = useToast()

const url = ref('https://')
const name = ref('')
const whose = ref<'mine' | 'org'>('mine')
const auth = ref(emptyAuth())
const headerRows = ref<HeaderRow[]>([])
const selected = ref<string[]>([])

const probe = useProbeMcpServerMutation()
const create = useCreateMcpServerMutation()
const startSignIn = useStartMcpOAuthMutation()
// Whose secrets a {{SECRET}} value is: the scope the server will have.
const scope = computed(() => whose.value === 'org' ? 'org' as const : 'personal' as const)
const result = ref<McpProbeResponse | null>(null)
// What the result was for: changing any of it asks for a new check.
const checkedFor = ref('')
const signature = computed(() => JSON.stringify([url.value.trim(), auth.value, headerRows.value, whose.value]))
const stale = computed(() => !!result.value && checkedFor.value !== signature.value)

const urlError = computed(() => {
  const u = url.value.trim()
  if (!u || u === 'https://') return null
  if (!/^https?:\/\/[^\s/]+/.test(u)) return 'Start with https:// and the server\'s address'
  if (u.length > 2000) return 'Up to 2,000 characters'
  return null
})
const nameError = ref<string | null>(null)
const headersOk = computed(() => headerRows.value.every(r => !headerProblem(r)))
const canCheck = computed(() => /^https?:\/\/[^\s/]+/.test(url.value.trim()) && !urlError.value && headersOk.value)

watch(() => url.value.trim(), () => {
  // Another server: what was found and picked is no longer about it.
  result.value = null
  selected.value = []
})

// ① From the directory (servers we connected to ourselves) or its URL pasted.
const source = ref<'url' | 'directory'>('url')
const directoryQ = useMcpDirectoryQuery()
const directory = computed(() => directoryQ.data.value?.data ?? [])
const picked = ref<McpDirectoryEntry | null>(null)
async function pick(entry: McpDirectoryEntry) {
  url.value = entry.url
  name.value = entry.name
  await nextTick() // the URL watcher clears what was found and picked first
  picked.value = entry
  source.value = 'url'
  await check()
}

async function check() {
  if (!canCheck.value) return
  const sig = signature.value
  try {
    const res = await probe.mutateAsync({
      url: url.value.trim(),
      auth_type: auth.value.type === 'none' ? null : auth.value.type,
      auth_config: authConfigOf(auth.value),
      headers: headersOf(headerRows.value),
      org_server: whose.value === 'org'
    })
    result.value = res.data
    checkedFor.value = sig
    // It signs in on its own page: that is how it will be added (the check stays current).
    if (res.data.sign_in === 'oauth') {
      auth.value = { ...auth.value, type: 'oauth' }
      checkedFor.value = signature.value
    }
    if (res.data.connected) {
      if (!name.value.trim() && res.data.server_name) name.value = res.data.server_name.slice(0, 100)
      const names = new Set((res.data.tools ?? []).map(t => t.name))
      selected.value = selected.value.filter(n => names.has(n))
      // A directory server: the tools we suggest, those it has without warnings, start picked.
      if (picked.value?.url === url.value.trim() && !selected.value.length) {
        const clean = new Set((res.data.tools ?? []).filter(t => !t.flags.length).map(t => t.name))
        selected.value = picked.value.suggested_tools.filter(n => clean.has(n))
      }
    }
  } catch (err: unknown) {
    toast.add({ title: 'Couldn\'t check it', description: getErrorMessage(err, ''), color: 'error' })
  }
}

const connected = computed(() => !!result.value?.connected && !stale.value)
const failed = computed(() => !!result.value && !result.value.connected && !stale.value)
const step = computed(() => connected.value ? 3 : result.value ? 2 : 1)

const oauth = computed(() => auth.value.type === 'oauth')
const saved = ref(false)
async function add() {
  nameError.value = null
  const n = name.value.trim()
  if (n.length < 2 || n.length > 100) {
    nameError.value = 'Give it a name (2–100 characters)'
    document.getElementById('mcp-name')?.focus()
    return
  }
  const hashes = new Map((result.value?.tools ?? []).map(t => [t.name, t.hash]))
  try {
    const res = await create.mutateAsync({
      name: n,
      url: url.value.trim(),
      auth_type: auth.value.type === 'none' ? null : auth.value.type,
      auth_config: authConfigOf(auth.value),
      headers: headersOf(headerRows.value),
      org_server: whose.value === 'org',
      // Turned on only if each is still what was shown here.
      tools_on: connected.value ? selected.value.map(t => ({ name: t, hash: hashes.get(t)! })).filter(t => t.hash) : []
    })
    saved.value = true
    const data = res.data
    if (oauth.value) {
      // Saved; now its sign-in page. Back at /mcp-servers/oauth/callback, its tools are listed to choose from.
      try {
        const started = await startSignIn.mutateAsync(data.id)
        window.location.assign(started.data.authorization_url)
      } catch (err: unknown) {
        toast.add({ title: 'Added — but signing in didn\'t start', description: getErrorMessage(err, ''), color: 'warning' })
        await navigateTo(`/mcp-servers/${data.id}#connection`)
      }
      return
    }
    const keptOff = data.tools_kept_off ?? []
    if (keptOff.length && connected.value) {
      toast.add({
        title: 'Added — some tools were left off',
        description: `${keptOff.join(', ')} changed since the check, or the server didn't list ${keptOff.length === 1 ? 'it' : 'them'}. Review them on the Tools tab.`,
        color: 'warning'
      })
    } else {
      toast.add({ title: `${data.name} added`, description: data.tool_count ? `${data.tool_count} tool${data.tool_count === 1 ? '' : 's'} on` : undefined, color: 'success' })
    }
    await navigateTo(`/mcp-servers/${data.id}${keptOff.length || !data.tool_count ? '#tools' : ''}`)
  } catch (err: unknown) {
    const code = getErrorCode(err)
    if (code === 'NAME_EXISTS') {
      nameError.value = getErrorMessage(err, 'That name is taken here')
      document.getElementById('mcp-name')?.focus()
      return
    }
    toast.add({ title: 'Couldn\'t add it', description: getErrorMessage(err, ''), color: 'error' })
  }
}

const dirty = computed(() => !saved.value && (url.value.trim() !== 'https://' || !!name.value.trim()))
onBeforeRouteLeave(() => !dirty.value || window.confirm('Leave without adding this server?'))
</script>

<template>
  <UDashboardPanel id="mcp-servers-new">
    <template #header>
      <UDashboardNavbar title="Add an MCP server">
        <template #leading>
          <UDashboardSidebarCollapse />
        </template>
      </UDashboardNavbar>
    </template>

    <template #body>
      <div class="primary-aa max-w-3xl space-y-6">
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
          v-if="tierBlocked"
          class="rounded-xl border border-default bg-muted/20 p-8 text-center space-y-3"
        >
          <p class="text-sm font-semibold">
            MCP servers come with Pro
          </p>
          <UButton
            to="/settings/billing"
            size="sm"
            label="View plans"
          />
        </div>

        <template v-else>
          <ol
            class="flex flex-wrap gap-x-6 gap-y-1 text-sm"
            aria-label="Steps"
          >
            <li
              v-for="(label, i) in ['Where it is', 'Connect', 'Choose tools']"
              :key="label"
              class="flex items-center gap-2"
              :class="step === i + 1 ? 'font-semibold' : step > i + 1 ? 'text-default' : 'text-toned'"
              :aria-current="step === i + 1 ? 'step' : undefined"
            >
              <span
                class="inline-flex items-center justify-center size-6 rounded-full text-xs border"
                :class="step > i + 1 ? 'bg-primary text-inverted border-primary' : step === i + 1 ? 'border-primary text-default' : 'border-default'"
                aria-hidden="true"
              >
                <UIcon
                  v-if="step > i + 1"
                  name="i-lucide-check"
                  class="size-3.5"
                />
                <template v-else>{{ i + 1 }}</template>
              </span>
              {{ label }}
            </li>
          </ol>

          <!-- ① Where it is -->
          <section
            class="rounded-2xl border border-default p-4 sm:p-5 space-y-4"
            aria-labelledby="mcp-step-1"
          >
            <h2
              id="mcp-step-1"
              class="text-base font-semibold"
            >
              Where is the server?
            </h2>
            <UTabs
              v-model="source"
              :items="[{ label: 'Paste its URL', value: 'url' }, { label: 'From the directory', value: 'directory' }]"
              :content="false"
              size="sm"
              aria-label="Where it comes from"
              :ui="{ trigger: 'data-[state=inactive]:text-toned' }"
            />
            <div
              v-if="source === 'directory'"
              class="space-y-2"
              data-testid="mcp-directory"
            >
              <p class="text-sm text-toned">
                Servers we connected to ourselves, at the address their makers give.
              </p>
              <ul class="grid grid-cols-1 sm:grid-cols-2 gap-2">
                <li
                  v-for="e in directory"
                  :key="e.key"
                >
                  <button
                    type="button"
                    class="w-full h-full text-left rounded-xl border border-default p-3 space-y-1 hover:bg-elevated/50 focus-visible:outline-2 focus-visible:outline-primary"
                    :aria-label="`Add ${e.name}`"
                    @click="pick(e)"
                  >
                    <span class="flex flex-wrap items-center gap-2">
                      <span class="text-sm font-semibold">{{ e.name }}</span>
                      <UBadge
                        size="md"
                        variant="outline"
                        :color="e.auth === 'oauth' ? 'info' : 'neutral'"
                      >
                        {{ e.auth === 'oauth' ? 'Sign in on its page' : 'No sign-in' }}
                      </UBadge>
                    </span>
                    <span class="block text-xs text-toned">{{ e.description }}</span>
                    <span class="block text-xs text-toned">{{ e.checked === 'connected' ? 'Connected' : 'Sign-in found' }} by us on {{ e.checked_on }}</span>
                  </button>
                </li>
              </ul>
              <p
                v-if="directoryQ.isError.value"
                class="text-sm text-error-700 dark:text-error-300"
              >
                Couldn't load the directory — paste a URL instead.
              </p>
            </div>
            <template v-else>
              <UFormField
                label="Its URL"
                name="url"
                required
                :error="urlError ?? undefined"
                help="The address its makers give for MCP — often ending in /mcp."
              >
                <UInput
                  v-model="url"
                  placeholder="https://mcp.example.com/mcp"
                  class="w-full"
                  autocomplete="off"
                  @keydown.enter.prevent="check"
                />
              </UFormField>
              <div class="grid grid-cols-1 sm:grid-cols-2 gap-4">
                <UFormField
                  label="Name"
                  name="name"
                  :error="nameError ?? undefined"
                  help="What you and your agents call it."
                >
                  <UInput
                    id="mcp-name"
                    v-model="name"
                    placeholder="e.g. Linear"
                    maxlength="100"
                    class="w-full"
                  />
                </UFormField>
                <UFormField
                  v-if="org && isManager"
                  label="Whose"
                  name="whose"
                >
                  <URadioGroup
                    v-model="whose"
                    :items="[{ label: 'Yours', value: 'mine', description: 'Your agents use it.' }, { label: org.name, value: 'org', description: 'The organization\'s agents use it; its owner and admins manage it.' }]"
                  />
                </UFormField>
              </div>
              <p
                v-if="picked && picked.url === url.trim()"
                class="text-xs text-toned"
              >
                From the directory — its makers' page: <a
                  :href="picked.docs"
                  target="_blank"
                  rel="noopener noreferrer"
                  class="underline"
                >{{ picked.docs }}</a>
              </p>
              <div
                v-if="step === 1"
                class="flex justify-end"
              >
                <UButton
                  label="Check server"
                  trailing-icon="i-lucide-arrow-right"
                  :loading="probe.isPending.value"
                  :disabled="!canCheck"
                  @click="check"
                />
              </div>
            </template>
          </section>

          <!-- ② Connect -->
          <section
            v-if="result"
            class="rounded-2xl border border-default p-4 sm:p-5 space-y-4"
            aria-labelledby="mcp-step-2"
          >
            <h2
              id="mcp-step-2"
              class="text-base font-semibold"
            >
              Connect
            </h2>
            <McpServerProbeResult
              v-if="!stale"
              :result="result"
            />
            <p
              v-else
              class="text-sm text-toned"
            >
              You changed how it connects — check it again.
            </p>
            <p
              v-if="result.reason === 'auth' && result.sign_in !== 'oauth' && !stale"
              class="text-sm"
            >
              It asks you to sign in. Give the token or key its makers gave you, then check again.
            </p>
            <p
              v-if="result.sign_in === 'oauth' && !stale"
              class="text-sm"
            >
              It signs in on its own page. Add it, sign in there, then choose its tools.
            </p>
            <McpServerAuthFields
              v-model="auth"
              :scope="scope"
              data-testid="mcp-auth"
            />
            <McpServerHeaderRows
              v-model="headerRows"
              :scope="scope"
            />
            <div class="flex flex-wrap justify-end gap-2">
              <UButton
                v-if="oauth"
                label="Add and sign in"
                icon="i-lucide-log-in"
                :loading="create.isPending.value || startSignIn.isPending.value"
                @click="add"
              />
              <UButton
                v-if="failed && !oauth && result.reason !== 'blocked'"
                label="Add anyway"
                color="neutral"
                variant="outline"
                :loading="create.isPending.value"
                @click="add"
              />
              <UButton
                v-if="!oauth"
                :label="connected ? 'Check again' : 'Check server'"
                :color="connected ? 'neutral' : 'primary'"
                :variant="connected ? 'outline' : 'solid'"
                :loading="probe.isPending.value"
                :disabled="!canCheck"
                @click="check"
              />
            </div>
          </section>

          <!-- ③ Choose tools -->
          <section
            v-if="connected && result?.tools"
            class="rounded-2xl border border-default p-4 sm:p-5 space-y-4"
            aria-labelledby="mcp-step-3"
          >
            <h2
              id="mcp-step-3"
              class="text-base font-semibold"
            >
              Choose tools
            </h2>
            <McpServerToolChoice
              v-model="selected"
              :tools="result.tools"
            />
          </section>

          <div
            v-if="connected"
            class="flex flex-wrap items-center justify-end gap-3"
          >
            <span class="text-sm text-toned">
              {{ selected.length ? `${selected.length} tool${selected.length === 1 ? '' : 's'} will be on` : 'No tool on yet — you can turn them on later' }}
            </span>
            <UButton
              label="Add server"
              icon="i-lucide-plus"
              :loading="create.isPending.value"
              @click="add"
            />
          </div>
        </template>
      </div>
    </template>
  </UDashboardPanel>
</template>
