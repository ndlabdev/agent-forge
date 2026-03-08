<script setup lang="ts">
import type { AgentForm } from '~/validations/agent'
import { useAgentQuery, useUpdateAgentMutation } from '~/queries/useAgents'
import { useStartRunMutation } from '~/queries/useRuns'

definePageMeta({ middleware: 'auth' })

const route = useRoute()
const toast = useToast()
const agentId = route.params.id as string

const { data: agentData, isLoading, isError } = useAgentQuery(agentId)
const updateAgent = useUpdateAgentMutation(agentId)
const startRun = useStartRunMutation(agentId)

const agent = computed(() => agentData.value?.data)

async function onSave(data: AgentForm) {
  try {
    await updateAgent.mutateAsync(data)
    toast.add({ title: 'Agent saved', color: 'success' })
  } catch (err: unknown) {
    const msg = getErrorMessage(err, 'Failed to save agent.')
    toast.add({ title: 'Error', description: msg, color: 'error' })
  }
}

const task = ref('')

async function onRun() {
  if (!task.value.trim()) return
  try {
    const res = await startRun.mutateAsync(task.value.trim())
    await navigateTo(`/runs/${res.data.id}`)
  } catch (err: unknown) {
    const msg = getErrorMessage(err, 'Failed to start run.')
    toast.add({ title: 'Error', description: msg, color: 'error' })
  }
}

const deleteTarget = ref<typeof agent.value>()

async function onDeleted() {
  await navigateTo('/agents')
}

const activeTab = ref('run')

const navItems = [
  { label: 'Run', value: 'run', icon: 'i-lucide-play', title: 'Run Agent', description: 'Describe the task you want this agent to perform.' },
  { label: 'Configuration', value: 'config', icon: 'i-lucide-settings', title: 'Configuration', description: 'Update agent settings, model preferences, and system prompt.' },
  { label: 'Schedules', value: 'schedules', icon: 'i-lucide-calendar-clock', title: 'Schedules', description: 'Automate agent runs with recurring schedules.' },
  { label: 'Memory', value: 'memory', icon: 'i-lucide-brain', title: 'Memory', description: 'View and manage stored knowledge and context.' },
  { label: 'Monitoring', value: 'monitoring', icon: 'i-lucide-activity', title: 'Monitoring', description: 'Track performance, latency, and error rates.' },
  { label: 'Webhooks', value: 'webhooks', icon: 'i-lucide-webhook', title: 'Webhooks', description: 'Configure endpoints to receive event notifications.' },
  { label: 'Versions', value: 'versions', icon: 'i-lucide-history', title: 'Version History', description: 'Review and restore previous configurations.' },
  { label: 'Alerts', value: 'notifications', icon: 'i-lucide-bell', title: 'Alert Settings', description: 'Configure when and how you receive notifications.' }
]

const activeSection = computed(() => navItems.find(item => item.value === activeTab.value)!)
</script>

<template>
  <div>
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
                  v-if="agent.is_public"
                  color="success"
                  variant="subtle"
                  size="xs"
                >
                  Public
                </UBadge>
              </template>
            </div>
          </template>

          <template #right>
            <UButton
              v-if="agent"
              icon="i-lucide-trash-2"
              color="error"
              variant="ghost"
              size="xs"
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

          <div class="rounded-xl border border-default bg-default overflow-hidden mt-6">
            <div class="flex min-h-120">
              <!-- Sidebar -->
              <div class="w-52 shrink-0 border-r border-default flex flex-col">
                <!-- Navigation -->
                <nav class="flex-1 p-2 space-y-0.5">
                  <UButton
                    v-for="item in navItems"
                    :key="item.value"
                    :icon="item.icon"
                    :label="item.label"
                    :color="activeTab === item.value ? 'primary' : 'neutral'"
                    :variant="activeTab === item.value ? 'soft' : 'ghost'"
                    block
                    class="justify-start"
                    @click="activeTab = item.value"
                  />
                </nav>

                <USeparator />

                <!-- Stats -->
                <div class="p-4 space-y-2">
                  <div class="flex items-center justify-between">
                    <span class="text-xs text-muted">Runs</span>
                    <span class="text-xs font-semibold tabular-nums">{{ agent.total_runs }}</span>
                  </div>
                  <div class="flex items-center justify-between">
                    <span class="text-xs text-muted">Success</span>
                    <span class="text-xs font-semibold tabular-nums text-green-600 dark:text-green-400">{{ agent.success_rate }}%</span>
                  </div>
                  <div class="flex items-center justify-between">
                    <span class="text-xs text-muted">Clones</span>
                    <span class="text-xs font-semibold tabular-nums">{{ agent.clone_count }}</span>
                  </div>
                </div>
              </div>

              <!-- Content -->
              <div class="flex-1 min-w-0 p-6">
                <!-- Section header -->
                <h2 class="text-base font-semibold">
                  {{ activeSection.title }}
                </h2>
                <p class="text-sm text-muted mt-1 mb-6">
                  {{ activeSection.description }}
                </p>

                <!-- Run -->
                <template v-if="activeTab === 'run'">
                  <UTextarea
                    v-model="task"
                    placeholder="Research the latest trends in AI agents and summarize them..."
                    :rows="5"
                    class="w-full"
                  />
                  <div class="mt-4">
                    <UButton
                      icon="i-lucide-play"
                      :loading="startRun.isPending.value"
                      :disabled="!task.trim()"
                      @click="onRun"
                    >
                      Run Agent
                    </UButton>
                  </div>
                </template>

                <!-- Configuration -->
                <AgentForm
                  v-else-if="activeTab === 'config'"
                  :initial="agent"
                  :loading="updateAgent.isPending.value"
                  @submit="onSave"
                />

                <!-- Schedules -->
                <AgentScheduleList
                  v-else-if="activeTab === 'schedules'"
                  :agent-id="agentId"
                />

                <!-- Memory -->
                <AgentMemoriesList
                  v-else-if="activeTab === 'memory'"
                  :agent-id="agentId"
                />

                <!-- Monitoring -->
                <AgentMonitoringTab
                  v-else-if="activeTab === 'monitoring'"
                  :agent-id="agentId"
                />

                <!-- Webhooks -->
                <AgentWebhookSettings
                  v-else-if="activeTab === 'webhooks'"
                  :agent-id="agentId"
                />

                <!-- Versions -->
                <AgentVersionHistory
                  v-else-if="activeTab === 'versions'"
                  :agent-id="agentId"
                  :current-version="agent.version"
                />

                <!-- Alerts -->
                <AgentNotificationSettings
                  v-else-if="activeTab === 'notifications'"
                  :agent-id="agentId"
                />
              </div>
            </div>
          </div>
        </div>
      </template>
    </UDashboardPanel>

    <AgentDeleteModal
      :agent="deleteTarget ?? null"
      @close="deleteTarget = undefined"
      @deleted="onDeleted"
    />
  </div>
</template>
