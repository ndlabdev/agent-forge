<script setup lang="ts">
import { AGENT_PLAN_KEY } from '~/composables/useAgentPlan'
import type { AgentForm } from '~/validations/agent'
import type { AgentDraft } from '~/types/eval'
import type { AgentStepsData } from '~/types/pipeline'
import { toPayloadStep } from '~/utils/pipelineRefs'
import type { AgentExport } from '~/types/agent'
import type { ApiResponse } from '~/types/api'

definePageMeta({ middleware: 'auth' })

const route = useRoute()
const toast = useToast()
const agentId = route.params.id as string

const { data: agentData, isLoading, isError } = useAgentQuery(agentId)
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
const deleteTarget = ref<typeof agent.value>()
const deleteAgent = useDeleteAgentMutation()

async function confirmDelete() {
  if (!deleteTarget.value) return
  try {
    await deleteAgent.mutateAsync(deleteTarget.value.id)
    toast.add({ title: 'Agent deleted', color: 'success' })
    await navigateTo('/agents')
  } catch (err: unknown) {
    const msg = getErrorMessage(err, 'Failed to delete agent.')
    toast.add({ title: 'Error', description: msg, color: 'error' })
  } finally {
    deleteTarget.value = undefined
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
  { label: 'Run', value: 'run', minAccess: 'use', group: 'use', icon: 'i-lucide-play', title: 'Run Agent', description: 'Describe the task you want this agent to perform.' },
  { label: 'Chat', value: 'chat', minAccess: 'use', group: 'use', icon: 'i-lucide-message-square-text', title: 'Chat', description: 'Have a multi-turn conversation with this agent.' },
  { label: 'Batch', value: 'batch', minAccess: 'automate', group: 'use', icon: 'i-lucide-layers', title: 'Batch Run', description: 'Run this agent with multiple inputs at once.', minTier: 'pro' },
  { label: 'Steps', value: 'steps', group: 'build', icon: 'i-lucide-list-checks', title: 'Steps', description: 'The agents this agent runs, in order. Each step can use the results of the steps before it.' },
  { label: 'Configuration', value: 'config', group: 'build', icon: 'i-lucide-settings', title: 'Configuration', description: 'Update agent settings, model preferences, and system prompt.' },
  { label: 'Knowledge', value: 'knowledge', group: 'build', icon: 'i-lucide-database', title: 'Knowledge Bases', description: 'Documents it reads before answering, and cites.' },
  { label: 'Versions', value: 'versions', group: 'build', icon: 'i-lucide-history', title: 'Version History', description: 'Review and restore previous configurations.' },
  { label: 'Examples', value: 'examples', group: 'improve', icon: 'i-lucide-graduation-cap', title: 'Learned Examples', description: 'Past runs the agent follows on similar tasks — learning without fine-tuning.' },
  { label: 'Memory', value: 'memory', minAccess: 'use', group: 'improve', icon: 'i-lucide-brain', title: 'Memory', description: 'Notes the agent always knows, and what it remembers about each person.' },
  { label: 'Evals', value: 'evals', group: 'improve', icon: 'i-lucide-clipboard-check', title: 'Eval Harness', description: 'Golden test cases scored by assertions + an LLM judge; detect regressions across changes.', minTier: 'pro' },
  { label: 'Optimize', value: 'optimize', group: 'improve', icon: 'i-lucide-wand-sparkles', title: 'Auto-Optimize', description: 'Learn a better system prompt from thumbs-down answers and failing evals — tested before you apply it.', minTier: 'pro' },
  { label: 'Schedules', value: 'schedules', minAccess: 'automate', group: 'automate', icon: 'i-lucide-calendar-clock', title: 'Schedules', description: 'Automate agent runs with recurring schedules.' },
  { label: 'Webhooks', value: 'webhooks', minAccess: 'automate', group: 'automate', icon: 'i-lucide-webhook', title: 'Webhooks', description: 'Configure endpoints to receive event notifications.', minTier: 'pro' },
  { label: 'Widget', value: 'widget', minAccess: 'automate', group: 'automate', icon: 'i-lucide-globe', title: 'Embed Widget', description: 'Embed this agent as a chat widget on your website.', minTier: 'pro' },
  { label: 'Connect', value: 'connect', group: 'automate', icon: 'i-lucide-plug', title: 'Connect', description: 'Call this agent from MCP clients (Claude Code, Cursor, VS Code…) and other agents over A2A.', minTier: 'pro' },
  { label: 'Team', value: 'team', group: 'automate', icon: 'i-lucide-users', title: 'Team Sharing', description: 'Assign this agent to organization members.' },
  { label: 'Monitoring', value: 'monitoring', minAccess: 'use', group: 'monitor', icon: 'i-lucide-activity', title: 'Monitoring', description: 'Track performance, latency, and error rates.' },
  { label: 'Alerts', value: 'notifications', minAccess: 'use', group: 'monitor', icon: 'i-lucide-bell', title: 'Alert Settings', description: 'Configure when and how you receive notifications.' }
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
        <UDashboardNavbar>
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
              <template v-if="agent">
                <span class="text-sm font-semibold truncate">{{ agent.name }}</span>
                <UBadge
                  color="neutral"
                  variant="outline"
                  size="xs"
                >
                  v{{ agent.version }}
                </UBadge>
                <UBadge
                  v-if="agent.org_id"
                  color="warning"
                  variant="subtle"
                  size="xs"
                >
                  Organization
                </UBadge>
              </template>
            </div>
          </template>

          <template #right>
            <UButton
              v-if="agent && canExport"
              icon="i-lucide-upload"
              color="neutral"
              variant="ghost"
              size="xs"
              label="Publish"
              aria-label="Publish to the Gallery"
              @click="publishing = true"
            />
            <UButton
              v-if="agent && canExport"
              icon="i-lucide-download"
              color="neutral"
              variant="ghost"
              size="xs"
              aria-label="Export agent"
              @click="onExport"
            />
            <UButton
              v-if="agent && canManage"
              icon="i-lucide-trash-2"
              color="error"
              variant="ghost"
              size="xs"
              aria-label="Delete agent"
              @click="deleteTarget = agent"
            />
          </template>
        </UDashboardNavbar>
      </template>

      <template #body>
        <!-- Loading -->
        <div v-if="isLoading">
          <USkeleton class="h-120 w-full rounded-xl" />
        </div>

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
          <UPageHeader
            :title="agent.name"
            :description="agent.description ?? ''"
            :ui="{
              title: 'text-xl',
              description: 'text-sm mt-1',
              root: 'py-0 pb-6'
            }"
          />

          <GalleryPublishModal
            v-model:open="publishing"
            :agent-id="agent.id"
            :default-name="agent.name"
            :default-description="agent.description"
          />

          <!-- A newer version of the Gallery listing it came from (MK3) -->
          <GalleryUpdateBanner
            :agent-id="agent.id"
            class="mb-6"
          />

          <!-- An organization's agent: what you may do with it, and why -->
          <AgentAccessBanner
            v-if="agent.org_id"
            :agent="agent"
            class="mb-6"
          />

          <!-- Mobile nav + slideover -->
          <AgentDetailSidebar
            :items="navItems"
            :groups="NAV_GROUPS"
            :active-tab="activeTab"
            :stats="agentStats"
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
                  @select="activeTab = $event"
                />
              </div>

              <!-- Content -->
              <div class="flex-1 min-w-0 p-4 sm:p-6">
                <h2 class="text-base font-semibold">
                  {{ activeSection.title }}
                </h2>
                <p class="text-sm text-muted mt-1 mb-6">
                  {{ activeSection.description }}
                </p>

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
                    <AgentOutputSchemaConfig :agent-id="agentId" />
                    <AgentGuardrailsConfig :agent-id="agentId" />
                    <AgentApprovalConfig :agent-id="agentId" />
                    <AgentCollaborationConfig :agent-id="agentId" />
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
                    :agent-tools="agent.tools"
                  />
                </KeepAlive>
              </div>
            </div>
          </div>
        </div>
      </template>
    </UDashboardPanel>

    <CommonConfirmModal
      :open="!!deleteTarget"
      title="Delete Agent"
      :description="`Are you sure you want to delete ${deleteTarget?.name}? This action cannot be undone.`"
      confirm-label="Delete"
      :loading="deleteAgent.isPending.value"
      @close="deleteTarget = undefined"
      @confirm="confirmDelete"
    />
  </div>
</template>
