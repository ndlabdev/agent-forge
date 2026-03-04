<script setup lang="ts">
import type { WorkflowForm } from '~/validations/workflow'
import { useWorkflowQuery, useUpdateWorkflowMutation, useStartWorkflowRunMutation, useWorkflowRunsQuery } from '~/queries/useWorkflows'

definePageMeta({ middleware: 'auth' })

const route = useRoute()
const toast = useToast()
const workflowId = route.params.id as string

const { data: workflowData, isLoading, isError } = useWorkflowQuery(workflowId)
const updateWorkflow = useUpdateWorkflowMutation(workflowId)
const startRun = useStartWorkflowRunMutation(workflowId)

const workflow = computed(() => workflowData.value?.data)

const { data: runsData } = useWorkflowRunsQuery(workflowId)
const runs = computed(() => runsData.value?.pages.flatMap(p => p.data) ?? [])

async function onSave(data: WorkflowForm) {
  try {
    const steps = data.steps.map((s, idx) => ({
      step_number: idx + 1,
      agent_id: s.agent_id,
      task_template: s.task_template,
      on_error: s.on_error
    }))
    await updateWorkflow.mutateAsync({
      name: data.name,
      description: data.description || undefined,
      steps
    })
    toast.add({ title: 'Workflow saved', color: 'success' })
  } catch (err: unknown) {
    const msg = getErrorMessage(err, 'Failed to save workflow.')
    toast.add({ title: 'Error', description: msg, color: 'error' })
  }
}

const input = ref('')

async function onRun() {
  if (!input.value.trim()) return
  try {
    const res = await startRun.mutateAsync(input.value.trim())
    await navigateTo(`/workflows/runs/${res.data.id}`)
  } catch (err: unknown) {
    const msg = getErrorMessage(err, 'Failed to start workflow run.')
    toast.add({ title: 'Error', description: msg, color: 'error' })
  }
}

const accordionItems = [
  {
    label: 'Run Workflow',
    icon: 'i-lucide-play',
    value: 'run',
    slot: 'run' as const
  },
  {
    label: 'Recent Runs',
    icon: 'i-lucide-history',
    value: 'runs',
    slot: 'runs' as const
  }
]
</script>

<template>
  <UDashboardPanel id="workflow-detail">
    <template #header>
      <UDashboardNavbar :title="workflow?.name ?? 'Workflow Detail'">
        <template #leading>
          <UDashboardSidebarCollapse />
        </template>
        <template #right>
          <UButton
            to="/workflows"
            color="neutral"
            variant="ghost"
            icon="i-lucide-arrow-left"
          >
            Back
          </UButton>
        </template>
      </UDashboardNavbar>
    </template>

    <template #body>
      <div class="max-w-2xl space-y-8">
        <div v-if="isLoading" class="space-y-4">
          <USkeleton class="h-10 w-full rounded-lg" />
          <USkeleton class="h-32 w-full rounded-lg" />
        </div>

        <CommonEmptyState
          v-else-if="isError"
          icon="i-lucide-git-branch"
          title="Workflow not found"
          description="This workflow may have been deleted."
        >
          <UButton
            to="/workflows"
            icon="i-lucide-arrow-left"
            color="neutral"
            variant="outline"
          >
            Back to Workflows
          </UButton>
        </CommonEmptyState>

        <template v-else-if="workflow">
          <WorkflowForm
            :initial="workflow"
            :loading="updateWorkflow.isPending.value"
            @submit="onSave"
          />

          <UAccordion
            :items="accordionItems"
            type="multiple"
            :default-value="['run']"
          >
            <template #run>
              <div class="space-y-3 pb-2">
                <p class="text-sm text-muted">
                  Provide the input for this workflow. It will be available as
                  <code
                    class="px-1 py-0.5 rounded bg-gray-100 dark:bg-gray-800 text-xs"
                    v-text="'{{input}}'"
                  />
                  in step templates.
                </p>
                <UTextarea
                  v-model="input"
                  placeholder="Describe the task or provide input data..."
                  :rows="4"
                  class="w-full"
                />
                <UButton
                  icon="i-lucide-play"
                  :loading="startRun.isPending.value"
                  :disabled="!input.trim()"
                  @click="onRun"
                >
                  Run Workflow
                </UButton>
              </div>
            </template>

            <template #runs>
              <div class="pb-2">
                <div v-if="runs.length === 0" class="py-6 text-center">
                  <p class="text-sm text-muted">No runs yet</p>
                </div>
                <div v-else class="space-y-2">
                  <NuxtLink
                    v-for="run in runs"
                    :key="run.id"
                    :to="`/workflows/runs/${run.id}`"
                    class="flex items-center gap-3 rounded-lg px-3 py-2.5 hover:bg-gray-50 dark:hover:bg-gray-800 transition-colors"
                  >
                    <RunStatusBadge :status="run.status" />
                    <div class="flex-1 min-w-0">
                      <p class="text-sm truncate">
                        {{ run.input }}
                      </p>
                      <p class="text-xs text-muted mt-0.5">
                        Step {{ run.current_step }}/{{ run.total_steps }}
                        <span v-if="run.duration_ms"> · {{ formatDuration(run.duration_ms) }}</span>
                        <span v-if="run.total_cost"> · {{ formatCost(run.total_cost) }}</span>
                      </p>
                    </div>
                    <span class="text-xs text-muted shrink-0">
                      {{ formatTimeAgo(run.created_at) }}
                    </span>
                  </NuxtLink>
                </div>
              </div>
            </template>
          </UAccordion>
        </template>
      </div>
    </template>
  </UDashboardPanel>
</template>
