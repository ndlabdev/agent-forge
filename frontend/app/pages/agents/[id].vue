<script setup lang="ts">
import { AGENT_PLAN_KEY } from '~/composables/useAgentPlan'
import type { AgentForm } from '~/validations/agent'
import type { AgentDraft } from '~/types/eval'
import type { AgentStepsData } from '~/types/pipeline'
import { toPayloadStep } from '~/utils/pipelineRefs'
import type { AgentExport, DeletedAgentGone } from '~/types/agent'
import type { ApiResponse } from '~/types/api'

definePageMeta({ middleware: 'auth' })

const route = useRoute()
const toast = useToast()
const agentId = route.params.id as string

const { data: agentData, isLoading, isError, error: agentError } = useAgentQuery(agentId)
// In the trash, and yours to restore: the server says so with 410 (docs/AGENTS_UI_PLAN.md §7).
const deletedInfo = computed(() => {
  const d = (agentError.value as { data?: { detail?: DeletedAgentGone } } | null)?.data?.detail
  return d?.code === 'AGENT_DELETED' ? d : null
})
const restore = useRestoreAgentMutation()
async function onRestore() {
  try {
    const res = await restore.mutateAsync(agentId)
    const r = res.data.restored
    toast.add({
      title: `${res.data.name} restored`,
      description: [r.schedules_resumed ? `${r.schedules_resumed} schedule${r.schedules_resumed === 1 ? '' : 's'} back on` : '',
        r.prompt_missing ? 'its Prompt Library prompt was deleted meanwhile' : ''].filter(Boolean).join(' · ') || undefined,
      color: r.prompt_missing ? 'warning' : 'success'
    })
  } catch (err: unknown) {
    toast.add({ title: 'Couldn\'t restore it', description: getErrorMessage(err, ''), color: 'error' })
  }
}
const updateAgent = useUpdateAgentMutation(agentId)

const agent = computed(() => agentData.value?.data)

const { api } = useApi()

async function onExport() {
  if (!agent.value) return
  if (agent.value.pipeline?.length) {
    // Its steps run other agents: the server packs those into the file too.
    try {
      const res = await api<ApiResponse<AgentExport>>(`/agents/${agentId}/export`)
      downloadJson(res.data, `${agent.value.name}.json`)
      toast.add({ title: 'Agent exported', description: 'The file includes the agents its steps use.', color: 'success' })
    } catch (err: unknown) {
      toast.add({ title: 'Error', description: getErrorMessage(err, 'Failed to export agent.'), color: 'error' })
    }
    return
  }
  const { name, description, system_prompt, model_preference, tools, max_steps, max_budget, is_public } = agent.value
  const exportData = { export_version: 1, name, description, system_prompt, model_preference, tools, max_steps, max_budget, is_public }
  downloadJson(exportData, `${name}.json`)
  toast.add({ title: 'Agent exported', color: 'success' })
}

// Test before saving: the form's settings run on a test suite; the result is
// shown in the Evals tab.
const draftToTest = ref<AgentDraft | null>(null)
const evalFocus = ref<{ suiteId: string, runId: string } | null>(null)
function onDraftTestStarted(started: { suiteId: string, runId: string }) {
  draftToTest.value = null
  evalFocus.value = started
  activeTab.value = 'evals'
}

const configForm = ref<{ markSaved: () => void } | null>(null)
async function onSave(data: AgentForm) {
  try {
    await updateAgent.mutateAsync(data)
    configForm.value?.markSaved()
    toast.add({ title: 'Agent saved', color: 'success' })
  } catch (err: unknown) {
    const msg = getErrorMessage(err, 'Failed to save agent.')
    toast.add({ title: 'Error', description: msg, color: 'error' })
  }
}

// Publishing it to the Gallery (MK4): its owner's, or an organization's owner or admin's call.
const publishing = ref(false)
const CONFIG_SECTIONS = [
  { id: 'cfg-basics', label: 'Basics' },
  { id: 'cfg-instructions', label: 'Instructions' },
  { id: 'cfg-model', label: 'Model & tools' },
  { id: 'cfg-limits', label: 'Limits' },
  { id: 'cfg-output', label: 'Output' },
  { id: 'cfg-guardrails', label: 'Guardrails' },
  { id: 'cfg-approvals', label: 'Approvals' },
  { id: 'cfg-collaboration', label: 'Collaboration' }
]
function toSection(id: string) {
  const el = document.getElementById(id)
  el?.scrollIntoView({ behavior: 'smooth', block: 'start' })
  el?.querySelector<HTMLElement>('input, textarea, button, [tabindex]')?.focus({ preventScroll: true })
}

const deleteTarget = ref<typeof agent.value | null>(null)
async function onDeleted() {
  await navigateTo('/agents')
}

const duplicate = useDuplicateAgentMutation()
async function onDuplicate() {
  try {
    const res = await duplicate.mutateAsync(agentId)
    toast.add({ title: `${res.data.name} made`, description: 'Its settings and knowledge — not its memory, runs or schedules.', color: 'success' })
    await navigateTo(`/agents/${res.data.id}#config`)
  } catch (err: unknown) {
    toast.add({ title: 'Couldn\'t duplicate it', description: getErrorMessage(err, ''), color: 'error' })
  }
}

const { data: userData } = useUserQuery()
// Its Pro tabs go by the agent's plan (its organization's, else yours) — what
// the server checks them against. The step editor reads it too.
const { plan: agentPlan } = useAgentPlan(agentId)
provide(AGENT_PLAN_KEY, agentPlan)

// The agent's tabs, in a few groups: what everyone uses is always shown, the
// rest opens on demand (components/agent/DetailNav.vue).
const NAV_GROUPS = [
  { id: 'use', label: 'Use', core: true },
  { id: 'build', label: 'Build', core: true },
  { id: 'improve', label: 'Improve' },
  { id: 'automate', label: 'Automate & share' },
  { id: 'monitor', label: 'Monitor' }
] as const

const allNavItems = [
  { label: 'Overview', value: 'overview', group: 'use', icon: 'i-lucide-layout-dashboard', title: 'Overview', description: 'What it has, how it has been doing, and a way into each part.' },
  { label: 'Run', value: 'run', minAccess: 'use', group: 'use', icon: 'i-lucide-play', title: 'Run', description: 'Give it a task. It works on its own and shows each step.' },
  { label: 'Chat', value: 'chat', minAccess: 'use', group: 'use', icon: 'i-lucide-message-square-text', title: 'Chat', description: 'A conversation: it remembers what was said earlier in it.' },
  { label: 'Run on a list', value: 'batch', minAccess: 'automate', group: 'use', icon: 'i-lucide-table', title: 'Run on a list', description: 'Give it a spreadsheet or a list: it runs once per row, and you get the table back with its answers in new columns.', minTier: 'pro' },
  { label: 'Steps', value: 'steps', group: 'build', icon: 'i-lucide-list-checks', title: 'Steps', description: 'The agents this agent runs, in order. Each step can use the results of the steps before it.' },
  { label: 'Configuration', value: 'config', group: 'build', icon: 'i-lucide-settings', title: 'Configuration', description: 'Its instructions, model, tools and limits — and what it checks and asks before acting.' },
  { label: 'Knowledge', value: 'knowledge', group: 'build', icon: 'i-lucide-database', title: 'Knowledge Bases', description: 'Documents it reads before answering, and cites.' },
  { label: 'Versions', value: 'versions', group: 'build', icon: 'i-lucide-history', title: 'Versions', description: 'Every saved change — compare them, or go back to one.' },
  { label: 'Examples', value: 'examples', group: 'improve', icon: 'i-lucide-graduation-cap', title: 'Learned Examples', description: 'Good past runs it follows on similar tasks.' },
  { label: 'Memory', value: 'memory', minAccess: 'use', group: 'improve', icon: 'i-lucide-brain', title: 'Memory', description: 'Notes the agent always knows, and what it remembers about each person.' },
  { label: 'Evals', value: 'evals', group: 'improve', icon: 'i-lucide-clipboard-check', title: 'Evals', description: 'Test cases it should get right — run them after a change to see what got worse.', minTier: 'pro' },
  { label: 'Optimize', value: 'optimize', group: 'improve', icon: 'i-lucide-wand-sparkles', title: 'Auto-Optimize', description: 'Better instructions learned from answers rated down and failing tests — tested before you apply them.', minTier: 'pro' },
  { label: 'Schedules', value: 'schedules', minAccess: 'automate', group: 'automate', icon: 'i-lucide-calendar-clock', title: 'Schedules', description: 'Run it on its own at set times.' },
  { label: 'Webhooks', value: 'webhooks', minAccess: 'automate', group: 'automate', icon: 'i-lucide-webhook', title: 'Webhooks', description: 'A URL other apps call to start a run — and where its answer is sent.', minTier: 'pro' },
  { label: 'Widget', value: 'widget', minAccess: 'automate', group: 'automate', icon: 'i-lucide-globe', title: 'Website widget', description: 'A chat on your website, answered by this agent.', minTier: 'pro' },
  { label: 'Connect', value: 'connect', group: 'automate', icon: 'i-lucide-plug', title: 'Connect', description: 'Call this agent from MCP clients (Claude Code, Cursor, VS Code…) and other agents over A2A.', minTier: 'pro' },
  { label: 'Team', value: 'team', group: 'automate', icon: 'i-lucide-users', title: 'Team', description: 'Who in the organization may use it, automate it or change it.' },
  { label: 'Monitoring', value: 'monitoring', minAccess: 'use', group: 'monitor', icon: 'i-lucide-activity', title: 'Monitoring', description: 'Runs, success, time and cost over time.' },
  { label: 'Alerts', value: 'notifications', minAccess: 'use', group: 'monitor', icon: 'i-lucide-bell', title: 'Alerts', description: 'When to tell you about its runs, and how.' }
] as const

// An agent with steps has no prompt, model, tools or memory of its own — its
// steps' agents do — so the tabs about those don't apply to it.
const isMultiStep = computed(() => !!agent.value?.pipeline?.length)
const SINGLE_STEP_ONLY = new Set(['config', 'knowledge', 'examples', 'memory', 'optimize'])

// Your access to this agent (the server's, GET /agents/{id}): a tab that
// doesn't say otherwise needs manage — the same strictest default as the server.
const ACCESS_ORDER: Record<string, number> = { use: 1, automate: 2, manage: 3 }
const myAccess = computed(() => agent.value?.access ?? 'use')
const canManage = computed(() => myAccess.value === 'manage')
// Exporting hands its prompt outside: an organization's agent, only its owner and admins
// (the server says why you have access: "role" is being one of them, in the agent's organization).
const canExport = computed(() => canManage.value && (!agent.value?.org_id || agent.value.access_via === 'role'))

const navItems = computed(() => allNavItems.filter((item) => {
  const need = 'minAccess' in item ? item.minAccess : 'manage'
  if ((ACCESS_ORDER[myAccess.value] ?? 0) < (ACCESS_ORDER[need] ?? 3)) return false
  if (item.value === 'steps') return isMultiStep.value
  if (isMultiStep.value && SINGLE_STEP_ONLY.has(item.value)) return false
  if (!('minTier' in item)) return true
  return (TIER_ORDER[agentPlan.value] ?? 0) >= (TIER_ORDER[item.minTier] ?? 0)
}))

async function onSaveSteps(data: AgentStepsData) {
  try {
    await updateAgent.mutateAsync({
      name: data.name,
      description: data.description || null,
      is_public: data.is_public,
      pipeline: data.steps.map(toPayloadStep)
    })
    toast.add({ title: 'Steps saved', color: 'success' })
  } catch (err: unknown) {
    const msg = getErrorMessage(err, 'Failed to save the steps.')
    toast.add({ title: 'Error', description: msg, color: 'error' })
  }
}

const activeTab = useTabHash(new Set(allNavItems.map(i => i.value)))
// Its managers land on the Overview (Q1); others on Run — unless a link names a tab.
const landed = ref(!!route.hash)
watch(canManage, (manages) => {
  if (!landed.value && agent.value) {
    landed.value = true
    if (manages && activeTab.value === 'run') activeTab.value = 'overview'
  }
}, { immediate: true })

const overviewQ = useAgentOverviewQuery(agentId, canManage)
const overview = computed(() => overviewQ.data.value?.data ?? null)
// Groups with something on are shown open; a few tabs show a count (§3.3).
const alsoOpen = computed(() => {
  const o = overview.value
  if (!o) return []
  return [
    ...(o.schedules.active || o.webhooks || o.widget_on || o.members ? ['automate'] : []),
    ...(o.last_eval ? ['improve'] : [])
  ]
})
const navCounts = computed((): Record<string, number> => {
  const o = overview.value
  if (!o) return {}
  return { schedules: o.schedules.active + o.schedules.paused, knowledge: o.knowledge_bases, steps: o.steps }
})
const { modelLabels } = useAIModelMaps()
const { org: selectedOrg } = useOrgRole()
// Under its name: what it runs on, whose it is, what it has.
const facts = computed(() => {
  const a = agent.value
  if (!a) return []
  const out: string[] = [a.pipeline?.length ? `${a.pipeline.length} steps` : (modelLabels.value[a.model_preference] ?? a.model_preference)]
  out.push(a.org_id ? (a.org_id === selectedOrg.value?.id ? selectedOrg.value.name : 'Organization') : 'Yours')
  if (!a.pipeline?.length && a.tools.length) out.push(`${a.tools.length} tool${a.tools.length === 1 ? '' : 's'}`)
  const o = overview.value
  if (o?.knowledge_bases) out.push(`${o.knowledge_bases} knowledge base${o.knowledge_bases === 1 ? '' : 's'}`)
  if (o?.schedules.active) out.push(`${o.schedules.active} schedule${o.schedules.active === 1 ? '' : 's'} on`)
  if (o?.widget_on) out.push('widget on')
  out.push(`v${a.version}`)
  return out
})
const moreMenu = computed(() => [
  [
    ...(canExport.value ? [{ label: 'Publish to the Gallery', icon: 'i-lucide-upload', onSelect: () => { publishing.value = true } }] : []),
    ...(canManage.value ? [{ label: 'Duplicate', icon: 'i-lucide-copy', onSelect: onDuplicate }] : []),
    ...(canExport.value ? [{ label: 'Export as a file', icon: 'i-lucide-download', onSelect: onExport }] : [])
  ],
  ...(canManage.value ? [[{ label: 'Delete', icon: 'i-lucide-trash-2', color: 'error' as const, onSelect: () => { deleteTarget.value = agent.value } }]] : [])
].filter(g => g.length))

// A link to a tab the plan doesn't include (e.g. #optimize on Free) falls back
// to the first tab — once the plan and the agent are known, so a Pro user isn't
// moved while their profile loads, nor a link to #steps before the agent has.
watchEffect(() => {
  if (userData.value && agent.value && !navItems.value.some(item => item.value === activeTab.value)) {
    activeTab.value = navItems.value[0]!.value
  }
})

const activeSection = computed(() => navItems.value.find(item => item.value === activeTab.value) ?? navItems.value[0]!)

const agentStats = computed(() =>
  agent.value
    ? [
        { label: 'Runs', value: agent.value.total_runs },
        { label: 'Success', value: `${agent.value.success_rate}%`, color: 'text-green-700 dark:text-green-300' }
      ]
    : []
)
</script>

<template>
  <!-- primary-aa: the primary colour (active tab, buttons) at a shade that reads (AA). -->
  <div class="primary-aa contents">
    <UDashboardPanel id="agent-detail">
      <template #header>
        <AppNavbar>
          <template #leading>
            <UDashboardSidebarCollapse />
          </template>

          <template #title>
            <div class="flex items-center gap-2.5">
              <UButton
                to="/agents"
                icon="i-lucide-arrow-left"
                color="neutral"
                variant="ghost"
                size="xs"
                aria-label="Agents"
              />
              <USeparator
                orientation="vertical"
                class="h-4"
              />
              <span
                v-if="agent"
                class="text-sm font-semibold truncate"
              >Agents</span>
            </div>
          </template>

          <template #right>
            <UButton
              v-if="agent && navItems.some(i => i.value === 'run')"
              icon="i-lucide-play"
              size="sm"
              label="Run"
              class="primary-aa"
              @click="activeTab = 'run'"
            />
            <UButton
              v-if="agent && navItems.some(i => i.value === 'chat')"
              icon="i-lucide-message-square"
              size="sm"
              color="neutral"
              variant="outline"
              label="Chat"
              class="max-sm:hidden"
              @click="activeTab = 'chat'"
            />
            <UDropdownMenu
              v-if="agent && moreMenu.length"
              :items="moreMenu"
              :content="{ align: 'end' }"
            >
              <UButton
                icon="i-lucide-ellipsis"
                size="sm"
                color="neutral"
                variant="ghost"
                aria-label="More for this agent"
              />
            </UDropdownMenu>
          </template>
        </AppNavbar>
      </template>

      <template #body>
        <!-- Loading -->
        <div v-if="isLoading">
          <USkeleton class="h-120 w-full rounded-xl" />
        </div>

        <!-- In the trash: say so, and offer it back (docs/AGENTS_UI_PLAN.md §7) -->
        <UEmpty
          v-else-if="deletedInfo"
          icon="i-lucide-trash-2"
          :title="`${deletedInfo.name} was deleted`"
          :description="`Deleted ${formatTimeAgo(deletedInfo.deleted_at)}${deletedInfo.deleted_by ? ` by ${deletedInfo.deleted_by}` : ''}. You can restore it — with its memory, knowledge and settings — until ${new Date(deletedInfo.restorable_until).toLocaleDateString(undefined, { month: 'short', day: 'numeric' })}.`"
          :actions="[
            { label: 'Restore', icon: 'i-lucide-undo-2', loading: restore.isPending.value, onClick: onRestore },
            { label: 'Recently deleted', to: '/agents?view=deleted', color: 'neutral' as const, variant: 'outline' as const }
          ]"
          data-testid="agent-deleted"
        />

        <!-- Error -->
        <UEmpty
          v-else-if="isError"
          icon="i-lucide-bot-off"
          title="Agent not found"
          description="This agent may have been deleted or you don't have access to it."
          :actions="[
            { label: 'Back to Agents', to: '/agents', icon: 'i-lucide-arrow-left', color: 'neutral' as const, variant: 'outline' as const }
          ]"
        />

        <!-- Agent detail -->
        <div v-else-if="agent">
          <!-- Compact: its name, what it is, the facts — the tab's content near the top (§3.3). -->
          <header class="mb-4 space-y-1">
            <h1 class="text-xl font-semibold wrap-break-word">
              {{ agent.name }}
            </h1>
            <p
              v-if="agent.description"
              class="text-sm text-toned line-clamp-1"
              :title="agent.description"
            >
              {{ agent.description }}
            </p>
            <p
              class="text-xs text-toned"
              data-testid="agent-facts"
            >
              {{ facts.join(' · ') }}
            </p>
          </header>

          <GalleryPublishModal
            v-model:open="publishing"
            :agent-id="agent.id"
            :default-name="agent.name"
            :default-description="agent.description"
          />

          <!-- A newer version of the Gallery listing it came from (MK3) -->
          <GalleryUpdateBanner
            :agent-id="agent.id"
            class="mb-4"
          />

          <!-- An organization's agent: what you may do with it, and why -->
          <AgentAccessBanner
            v-if="agent.org_id"
            :agent="agent"
            class="mb-4"
          />

          <!-- Mobile nav + slideover -->
          <AgentDetailSidebar
            :items="navItems"
            :groups="NAV_GROUPS"
            :active-tab="activeTab"
            :stats="agentStats"
            :also-open="alsoOpen"
            :counts="navCounts"
            @select="activeTab = $event"
          />

          <div class="rounded-xl border border-default bg-default overflow-hidden lg:mt-6">
            <div class="flex min-h-120">
              <!-- Desktop sidebar -->
              <div class="hidden lg:flex w-52 shrink-0 border-r border-default flex-col">
                <AgentDetailNav
                  :items="navItems"
                  :groups="NAV_GROUPS"
                  :active-tab="activeTab"
                  :stats="agentStats"
                  :also-open="alsoOpen"
                  :counts="navCounts"
                  @select="activeTab = $event"
                />
              </div>

              <!-- Content -->
              <div class="flex-1 min-w-0 p-4 sm:p-6">
                <h2 class="text-base font-semibold">
                  {{ activeSection.title }}
                </h2>
                <p class="text-sm text-toned mt-1 mb-6">
                  {{ activeSection.description }}
                </p>

                <AgentOverviewTab
                  v-if="activeTab === 'overview'"
                  :agent="agent"
                  :overview="overview"
                  :loading="overviewQ.isLoading.value"
                  :error="overviewQ.error.value"
                  :evals-on="navItems.some(i => i.value === 'evals')"
                  @open-tab="activeTab = $event"
                />

                <KeepAlive>
                  <AgentRunTab
                    v-if="activeTab === 'run'"
                    :agent-id="agentId"
                  />
                </KeepAlive>

                <KeepAlive>
                  <ChatPanel
                    v-if="activeTab === 'chat'"
                    :agent-id="agentId"
                    :can-manage="canManage"
                  />
                </KeepAlive>

                <!-- Kept alive like the other tabs, so unsaved edits survive a look at
                     another tab; rebuilt only when a save (or a restore) makes a new version —
                     not when a finished run touches the agent. -->
                <KeepAlive>
                  <AgentStepsForm
                    v-if="activeTab === 'steps' && agent.pipeline"
                    :key="agent.version"
                    :initial="{ name: agent.name, description: agent.description, steps: agent.pipeline, is_public: agent.is_public }"
                    :space="agent.org_id ?? 'personal'"
                    name-label="Agent name"
                    submit-label="Save steps"
                    :loading="updateAgent.isPending.value"
                    @submit="onSaveSteps"
                  />
                </KeepAlive>

                <KeepAlive>
                  <div
                    v-if="activeTab === 'config'"
                    class="space-y-6"
                  >
                    <!-- Its parts, a click away (buttons: the URL's #… is the tab). -->
                    <nav
                      aria-label="Configuration sections"
                      class="flex flex-wrap gap-1 -mt-2"
                    >
                      <UButton
                        v-for="sec in CONFIG_SECTIONS"
                        :key="sec.id"
                        size="xs"
                        color="neutral"
                        variant="ghost"
                        :label="sec.label"
                        @click="toSection(sec.id)"
                      />
                    </nav>
                    <AgentForm
                      ref="configForm"
                      :initial="agent"
                      :loading="updateAgent.isPending.value"
                      is-edit
                      :testable="navItems.some(i => i.value === 'evals')"
                      @submit="onSave"
                      @test="draftToTest = $event"
                    />
                    <AgentEvalTestDraftModal
                      :open="!!draftToTest"
                      :agent-id="agentId"
                      :draft="draftToTest"
                      :prompt-linked="!!agent.prompt_template_id"
                      @close="draftToTest = null"
                      @suites="draftToTest = null; activeTab = 'evals'"
                      @started="onDraftTestStarted"
                    />
                    <AgentOutputSchemaConfig
                      id="cfg-output"
                      :agent-id="agentId"
                    />
                    <AgentGuardrailsConfig
                      id="cfg-guardrails"
                      :agent-id="agentId"
                    />
                    <AgentApprovalConfig
                      id="cfg-approvals"
                      :agent-id="agentId"
                    />
                    <AgentCollaborationConfig
                      id="cfg-collaboration"
                      :agent-id="agentId"
                    />
                  </div>
                </KeepAlive>

                <KeepAlive>
                  <AgentScheduleList
                    v-if="activeTab === 'schedules'"
                    :agent-id="agentId"
                  />
                </KeepAlive>

                <KeepAlive>
                  <AgentKnowledgeTab
                    v-if="activeTab === 'knowledge'"
                    :agent-id="agentId"
                    :org-id="agent.org_id"
                  />
                </KeepAlive>

                <KeepAlive>
                  <AgentExamplesTab
                    v-if="activeTab === 'examples'"
                    :agent-id="agentId"
                  />
                </KeepAlive>

                <KeepAlive>
                  <AgentMemoriesList
                    v-if="activeTab === 'memory' && canManage"
                    :agent-id="agentId"
                  />
                </KeepAlive>
                <!-- Someone who uses it: only what it remembers about them.
                     (Outside KeepAlive: it takes exactly one child, and a comment counts.) -->
                <KeepAlive>
                  <AgentMemoryPeople
                    v-if="activeTab === 'memory' && !canManage"
                    :agent-id="agentId"
                  />
                </KeepAlive>

                <KeepAlive>
                  <AgentMonitoringTab
                    v-if="activeTab === 'monitoring'"
                    :agent-id="agentId"
                  />
                </KeepAlive>

                <KeepAlive>
                  <AgentWebhookSettings
                    v-if="activeTab === 'webhooks'"
                    :agent-id="agentId"
                  />
                </KeepAlive>

                <KeepAlive>
                  <AgentVersionHistory
                    v-if="activeTab === 'versions'"
                    :agent-id="agentId"
                    :current-version="agent.version"
                    :multi-step="isMultiStep"
                  />
                </KeepAlive>

                <KeepAlive>
                  <AgentNotificationSettings
                    v-if="activeTab === 'notifications'"
                    :agent-id="agentId"
                  />
                </KeepAlive>

                <KeepAlive>
                  <AgentEvalTab
                    v-if="activeTab === 'evals'"
                    :agent-id="agentId"
                    :multi-step="isMultiStep"
                    :focus="evalFocus"
                  />
                </KeepAlive>

                <KeepAlive>
                  <AgentConnectTab
                    v-if="activeTab === 'connect'"
                    :agent-id="agentId"
                    :agent-name="agent.name"
                    :agent-description="agent.description"
                  />
                </KeepAlive>

                <KeepAlive>
                  <AgentOptimizeTab
                    v-if="activeTab === 'optimize'"
                    :agent-id="agentId"
                    @open-tab="activeTab = $event"
                  />
                </KeepAlive>

                <KeepAlive>
                  <AgentTeamTab
                    v-if="activeTab === 'team'"
                    :agent-id="agentId"
                    :org-id="agent.org_id"
                  />
                </KeepAlive>

                <KeepAlive>
                  <AgentWidgetTab
                    v-if="activeTab === 'widget'"
                    :agent-id="agentId"
                  />
                </KeepAlive>

                <KeepAlive>
                  <AgentBatchTab
                    v-if="activeTab === 'batch'"
                    :agent-id="agentId"
                    :agent-name="agent.name"
                    :needs-approval="!!agent.approval_config?.enabled || !!agent.pipeline?.some(s => s.step_type === 'approval')"
                    :agent-tools="agent.tools"
                    :output-fields="Object.keys((agent.output_schema?.properties ?? {}) as Record<string, unknown>)"
                  />
                </KeepAlive>
              </div>
            </div>
          </div>
        </div>
      </template>
    </UDashboardPanel>

    <AgentDeleteModal
      :agent="deleteTarget ?? null"
      @close="deleteTarget = null"
      @deleted="onDeleted"
    />
  </div>
</template>
