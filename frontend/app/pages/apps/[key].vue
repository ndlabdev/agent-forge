<script setup lang="ts">
import type { McpServerToolOut } from '~/types/mcp-server'
import { getErrorCode, getErrorMessage } from '~/utils/error'
import { APP_CATEGORIES, declaredRisk, peekReturn, rememberReturn, suggestedChoice } from '~/utils/apps'
import { MCP_RISK, mcpStatusOf } from '~/utils/mcp'
import { queryKeys } from '~/queries/keys'

definePageMeta({ middleware: 'auth' })

// One app (docs/CONNECTIONS_PLAN.md U1): how it's connected, and what agents
// may do in it — each action on or off, and whether it asks first. Just
// connected (?setup=1): the list starts as suggested (reads on, the rest
// asking, deletions and tools with warnings off) for the person to save.
const route = useRoute()
const router = useRouter()
const toast = useToast()
const key = computed(() => String(route.params.key))
const setup = computed(() => route.query.setup === '1')

const { data, isLoading } = useAppsQuery()
const app = computed(() => data.value?.data.apps.find(a => a.key === key.value) ?? null)
const can = computed(() => data.value?.data.can_connect ?? { personal: false, org: false, org_name: null })

const selectedId = ref<string | null>(null)
watch(app, (a) => {
  if (!a) return
  if (!selectedId.value || !a.connections.some(c => c.id === selectedId.value)) selectedId.value = a.connections[0]?.id ?? null
}, { immediate: true })
const connection = computed(() => app.value?.connections.find(c => c.id === selectedId.value) ?? null)

const { data: serverData, isLoading: toolsLoading } = useMcpServerQuery(() => selectedId.value ?? '', () => !!selectedId.value)
const tools = computed<McpServerToolOut[]>(() => (serverData.value?.data.tools ?? []).filter(t => t.state !== 'gone'))

// The list as the person is setting it: on, and asks first.
const choices = ref<Record<string, { on: boolean, ask_before: boolean }>>({})
watch(tools, (list) => {
  const next: Record<string, { on: boolean, ask_before: boolean }> = {}
  for (const t of list) {
    next[t.id] = choices.value[t.id] ?? (setup.value || t.state === 'new' ? suggestedChoice(t) : { on: t.is_enabled, ask_before: t.ask_before ?? true })
  }
  choices.value = next
}, { immediate: true })

const current = (t: McpServerToolOut) => ({ on: t.is_enabled && t.state === 'approved', ask_before: t.ask_before ?? true })
const changed = computed(() => tools.value.filter((t) => {
  const c = choices.value[t.id]
  const now = current(t)
  return c && (c.on !== now.on || (c.on && c.ask_before !== now.ask_before) || (c.on && t.state !== 'approved'))
}))
const onCount = computed(() => tools.value.filter(t => choices.value[t.id]?.on).length)

const apply = useApplyMcpToolsMutation()
async function save() {
  if (!connection.value || !changed.value.length) return
  try {
    const res = await apply.mutateAsync({
      serverId: connection.value.id,
      tools: changed.value.filter(t => t.current_hash).map(t => ({
        id: t.id, hash: t.current_hash!, on: choices.value[t.id]!.on, ask_before: choices.value[t.id]!.ask_before
      }))
    })
    const kept = res.data.kept
    toast.add({
      title: `${app.value?.name}: ${onCount.value} action${onCount.value === 1 ? '' : 's'} on`,
      description: kept.length ? `${kept.join(', ')} changed on the app's side — open it again to review.` : undefined,
      color: kept.length ? 'warning' : 'success'
    })
    if (setup.value) await router.replace({ query: {} })
  } catch (err: unknown) {
    toast.add({ title: 'Couldn\'t save', description: getErrorMessage(err), color: 'error' })
  }
}

const connect = useConnectAppMutation()
async function connectHere(org: boolean) {
  if (!app.value) return
  try {
    const res = await connect.mutateAsync({ key: app.value.key, org })
    if (res.data.authorization_url) {
      window.location.assign(res.data.authorization_url)
      return
    }
    selectedId.value = res.data.server.id
    await router.replace({ query: { setup: '1' } })
  } catch (err: unknown) {
    toast.add({ title: `Couldn't connect ${app.value.name}`, description: getErrorMessage(err), color: 'error' })
  }
}

const remove = useDeleteMcpServerMutation()
const queryClient = useQueryClient()
const confirmRemove = ref(false)
const inUse = ref(false)
async function disconnect(detach = false) {
  if (!connection.value) return
  try {
    await remove.mutateAsync({ id: connection.value.id, detach })
    await queryClient.invalidateQueries({ queryKey: queryKeys.apps.all })
    toast.add({ title: `${app.value?.name} disconnected`, color: 'success' })
    confirmRemove.value = false
    inUse.value = false
  } catch (err: unknown) {
    if (getErrorCode(err) === 'MCP_SERVER_IN_USE') inUse.value = true
    else toast.add({ title: 'Couldn\'t disconnect', description: getErrorMessage(err), color: 'error' })
  }
}

const back = ref<string | null>(null)
onMounted(() => {
  if (typeof route.query.return === 'string') rememberReturn(route.query.return)
  back.value = peekReturn()
})
function goBack() {
  const to = back.value
  rememberReturn(null)
  if (to) navigateTo(to)
}

function setOn(t: McpServerToolOut, on: boolean) {
  choices.value[t.id] = { ...choices.value[t.id]!, on }
}
function setAsk(t: McpServerToolOut, ask: boolean) {
  choices.value[t.id] = { ...choices.value[t.id]!, ask_before: ask }
}
</script>

<template>
  <UDashboardPanel id="app-detail">
    <template #header>
      <AppNavbar :title="app?.name ?? 'App'">
        <template #leading>
          <UDashboardSidebarCollapse />
        </template>
      </AppNavbar>
    </template>

    <template #body>
      <div class="primary-aa max-w-4xl space-y-6">
        <div class="flex flex-wrap items-center gap-3 text-sm">
          <UButton
            to="/apps"
            icon="i-lucide-arrow-left"
            label="Apps"
            color="neutral"
            variant="link"
            class="px-0"
          />
          <UButton
            v-if="back"
            icon="i-lucide-corner-up-left"
            label="Back to where you were"
            color="neutral"
            variant="outline"
            size="xs"
            data-testid="app-back"
            @click="goBack"
          />
        </div>

        <USkeleton
          v-if="isLoading"
          class="h-32 rounded-xl"
        />
        <UAlert
          v-else-if="!app"
          color="neutral"
          variant="subtle"
          title="No such app"
          :actions="[{ label: 'All apps', to: '/apps', color: 'neutral', variant: 'outline' }]"
        />

        <template v-else>
          <!-- What it is -->
          <section class="flex flex-wrap items-start gap-4">
            <span class="flex size-12 shrink-0 items-center justify-center rounded-xl bg-elevated">
              <UIcon
                :name="app.icon"
                class="size-6"
                aria-hidden="true"
              />
            </span>
            <div class="min-w-0 flex-1 space-y-1">
              <p class="text-xs font-medium text-toned">
                {{ APP_CATEGORIES[app.category] }}
              </p>
              <p class="text-sm text-pretty">
                {{ app.description }}
              </p>
              <p
                v-if="app.note"
                class="text-xs text-muted"
              >
                {{ app.note }}
              </p>
              <ULink
                :to="app.docs"
                target="_blank"
                class="text-xs"
              >
                Its makers' documentation
              </ULink>
            </div>
          </section>

          <!-- Not connected here -->
          <section
            v-if="!app.connections.length"
            class="space-y-3 rounded-xl border border-default p-4"
          >
            <p
              v-if="!app.available"
              class="text-sm"
            >
              Heedpilot isn't set up to connect to {{ app.name }} yet — an administrator adds Heedpilot's {{ app.name }} app first.
            </p>
            <template v-else-if="can.personal || can.org">
              <p class="text-sm text-toned">
                {{ app.auth === 'oauth' ? `You'll sign in to ${app.name} and allow Heedpilot, then choose what agents may do there.` : 'Its actions are listed next, for you to choose what agents may do.' }}
              </p>
              <div class="flex flex-wrap gap-2">
                <UButton
                  v-if="can.personal"
                  :label="can.org ? 'Connect for you' : `Connect ${app.name}`"
                  :loading="connect.isPending.value"
                  data-testid="app-connect"
                  @click="connectHere(false)"
                />
                <UButton
                  v-if="can.org"
                  :label="`Connect for ${can.org_name ?? 'the organization'}`"
                  :color="can.personal ? 'neutral' : 'primary'"
                  :variant="can.personal ? 'outline' : 'solid'"
                  :loading="connect.isPending.value"
                  @click="connectHere(true)"
                />
              </div>
            </template>
            <p
              v-else
              class="text-sm"
            >
              Apps come with the Pro and Business plans. <ULink to="/settings/billing">
                View plans
              </ULink>
            </p>
          </section>

          <template v-else>
            <!-- How it's connected -->
            <section class="space-y-3">
              <div
                v-if="app.connections.length > 1"
                class="flex flex-wrap gap-1.5"
                role="group"
                aria-label="Connection"
              >
                <UButton
                  v-for="c in app.connections"
                  :key="c.id"
                  size="xs"
                  :label="c.scope === 'org' ? (can.org_name ?? 'Organization') : 'Yours'"
                  :color="c.id === selectedId ? 'primary' : 'neutral'"
                  :variant="c.id === selectedId ? 'solid' : 'outline'"
                  :aria-pressed="c.id === selectedId"
                  @click="selectedId = c.id"
                />
              </div>
              <div
                v-if="connection"
                class="flex flex-wrap items-center gap-x-4 gap-y-2 rounded-xl border border-default p-4 text-sm"
              >
                <McpServerStatusPill :status="mcpStatusOf(connection)" />
                <span class="text-toned">
                  {{ connection.scope === 'org' ? `${can.org_name ?? 'Organization'}'s` : 'Yours' }}<template v-if="connection.signed_in_by_name">
                    · signed in as {{ connection.signed_in_by_name }}</template><template v-if="connection.used_by">
                    · used by {{ connection.used_by }} agent{{ connection.used_by === 1 ? '' : 's' }}</template>
                </span>
                <span class="ml-auto flex flex-wrap gap-2">
                  <UButton
                    v-if="connection.can_manage && connection.needs_sign_in"
                    size="xs"
                    label="Sign in again"
                    :loading="connect.isPending.value"
                    @click="connectHere(connection.scope === 'org')"
                  />
                  <UButton
                    size="xs"
                    color="neutral"
                    variant="ghost"
                    label="Advanced"
                    :to="`/mcp-servers/${connection.id}`"
                  />
                  <UButton
                    v-if="connection.can_manage"
                    size="xs"
                    color="error"
                    variant="outline"
                    label="Disconnect"
                    @click="confirmRemove = true"
                  />
                </span>
              </div>
              <UAlert
                v-if="confirmRemove && connection"
                color="warning"
                variant="subtle"
                :title="inUse ? `${connection.used_by} agent${connection.used_by === 1 ? ' uses' : 's use'} its actions` : `Disconnect ${app.name}?`"
                :description="inUse ? 'Disconnecting takes its actions out of those agents.' : 'Agents lose its actions. You can connect it again later.'"
                :actions="[
                  { label: inUse ? 'Take them out and disconnect' : 'Disconnect', color: 'error', loading: remove.isPending.value, onClick: () => disconnect(inUse) },
                  { label: 'Cancel', color: 'neutral', variant: 'outline', onClick: () => { confirmRemove = false; inUse = false } }
                ]"
              />
            </section>

            <!-- What agents may do there -->
            <section
              v-if="connection && !connection.needs_sign_in"
              class="space-y-3"
              aria-labelledby="app-actions"
            >
              <div class="flex flex-wrap items-end gap-3">
                <div class="min-w-0 flex-1">
                  <h2
                    id="app-actions"
                    class="font-semibold"
                  >
                    {{ setup ? `Choose what agents may do in ${app.name}` : 'What agents may do' }}
                  </h2>
                  <p class="text-sm text-toned">
                    Suggested: reading on its own, anything else asking you first, deletions off. Agents get only the actions on here — and only when you add them to an agent.
                  </p>
                </div>
                <UButton
                  v-if="connection.can_manage"
                  :label="setup ? `Turn on ${onCount} action${onCount === 1 ? '' : 's'}` : 'Save'"
                  :disabled="!changed.length"
                  :loading="apply.isPending.value"
                  data-testid="app-save"
                  @click="save"
                />
              </div>

              <USkeleton
                v-if="toolsLoading"
                class="h-40 rounded-xl"
              />
              <p
                v-else-if="!tools.length"
                class="text-sm text-toned"
              >
                It lists no actions yet.
              </p>
              <ul
                v-else
                class="divide-y divide-default rounded-xl border border-default"
                data-testid="app-actions"
              >
                <li
                  v-for="t in tools"
                  :key="t.id"
                  class="flex flex-wrap items-start gap-3 p-3"
                >
                  <USwitch
                    :model-value="choices[t.id]?.on"
                    :disabled="!connection.can_manage"
                    :aria-label="`${t.title || t.name}: on`"
                    class="mt-0.5"
                    @update:model-value="setOn(t, !!$event)"
                  />
                  <div class="min-w-0 flex-1 space-y-1">
                    <p class="flex flex-wrap items-center gap-2 text-sm">
                      <span class="font-medium">{{ t.title || t.name }}</span>
                      <UBadge
                        v-if="declaredRisk(t)"
                        size="sm"
                        :color="MCP_RISK[declaredRisk(t)!].color"
                        variant="outline"
                        :title="MCP_RISK[declaredRisk(t)!].hint"
                      >
                        {{ MCP_RISK[declaredRisk(t)!].label }}
                      </UBadge>
                      <UBadge
                        v-else
                        size="sm"
                        color="neutral"
                        variant="outline"
                        title="The app doesn't say whether it changes anything — so it asks first."
                      >
                        Doesn't say
                      </UBadge>
                      <UBadge
                        v-if="t.state === 'changed'"
                        size="sm"
                        color="warning"
                        variant="subtle"
                      >
                        Changed — review
                      </UBadge>
                    </p>
                    <p
                      v-if="t.description"
                      class="line-clamp-2 text-xs text-toned"
                      :title="t.description"
                    >
                      {{ t.description }}
                    </p>
                    <McpServerToolFlags :flags="t.flags ?? []" />
                  </div>
                  <label
                    v-if="choices[t.id]?.on"
                    class="flex items-center gap-2 text-xs"
                  >
                    <input
                      type="checkbox"
                      class="size-4 rounded accent-(--ui-primary)"
                      :checked="choices[t.id]?.ask_before"
                      :disabled="!connection.can_manage"
                      @change="setAsk(t, ($event.target as HTMLInputElement).checked)"
                    >
                    Asks first
                  </label>
                </li>
              </ul>
            </section>
          </template>
        </template>
      </div>
    </template>
  </UDashboardPanel>
</template>
