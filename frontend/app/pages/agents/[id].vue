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
</script>

<template>
  <UDashboardPanel id="agent-detail">
    <template #header>
      <UDashboardNavbar :title="agent?.name ?? 'Agent Detail'">
        <template #leading>
          <UDashboardSidebarCollapse />
        </template>
      </UDashboardNavbar>
    </template>

    <template #body>
      <div class="max-w-2xl space-y-8">
        <div
          v-if="isLoading"
          class="space-y-4"
        >
          <USkeleton class="h-10 w-full rounded-lg" />
          <USkeleton class="h-32 w-full rounded-lg" />
        </div>

        <!-- Not found / deleted -->
        <CommonEmptyState
          v-else-if="isError"
          icon="i-lucide-bot-off"
          title="Agent not found"
          description="This agent may have been deleted or you don't have access to it."
        >
          <UButton
            to="/agents"
            icon="i-lucide-arrow-left"
            color="neutral"
            variant="outline"
          >
            Back to Agents
          </UButton>
        </CommonEmptyState>

        <!-- Edit form -->
        <template v-else-if="agent">
          <AgentForm
            :initial="agent"
            :loading="updateAgent.isPending.value"
            @submit="onSave"
          />

          <USeparator />

          <!-- Run task -->
          <div class="space-y-3">
            <h3 class="text-base font-semibold">
              Run Agent
            </h3>
            <p class="text-sm text-muted">
              Describe the task you want this agent to perform.
            </p>
            <UTextarea
              v-model="task"
              placeholder="Research the latest trends in AI agents and summarize them..."
              :rows="4"
              class="w-full"
            />
            <UButton
              icon="i-lucide-play"
              :loading="startRun.isPending.value"
              :disabled="!task.trim()"
              @click="onRun"
            >
              Run Agent
            </UButton>
          </div>

          <USeparator />

          <!-- Schedules -->
          <AgentScheduleList :agent-id="agentId" />

          <USeparator />

          <!-- Agent Memory -->
          <AgentMemoriesList :agent-id="agentId" />
        </template>
      </div>
    </template>
  </UDashboardPanel>
</template>
