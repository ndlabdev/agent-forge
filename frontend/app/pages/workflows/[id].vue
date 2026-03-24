<script setup lang="ts">
import type { WorkflowForm } from '~/validations/workflow'
import { useWorkflowQuery, useUpdateWorkflowMutation, useDeleteWorkflowMutation } from '~/queries/useWorkflows'

definePageMeta({ middleware: 'auth' })

const route = useRoute()
const toast = useToast()
const workflowId = route.params.id as string

const { data: workflowData, isLoading, isError } = useWorkflowQuery(workflowId)
const updateWorkflow = useUpdateWorkflowMutation(workflowId)

const workflow = computed(() => workflowData.value?.data)

async function onSave(data: WorkflowForm) {
  try {
    const steps = data.steps.map((s, idx) => ({
      step_number: idx + 1,
      ...s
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

const deleteTarget = ref<typeof workflow.value>()
const deleteWorkflow = useDeleteWorkflowMutation()

async function confirmDelete() {
  if (!deleteTarget.value) return
  try {
    await deleteWorkflow.mutateAsync(deleteTarget.value.id)
    toast.add({ title: 'Workflow deleted', color: 'success' })
    await navigateTo('/workflows')
  } catch {
    toast.add({ title: 'Failed to delete workflow', color: 'error' })
  } finally {
    deleteTarget.value = undefined
  }
}

const navItems = Object.freeze([
  { label: 'Run', value: 'run', icon: 'i-lucide-play', title: 'Run Workflow', description: 'Provide input and trigger a workflow execution.' },
  { label: 'Configuration', value: 'config', icon: 'i-lucide-settings', title: 'Configuration', description: 'Update workflow name, description, and step definitions.' },
  { label: 'Run History', value: 'runs', icon: 'i-lucide-history', title: 'Run History', description: 'View past workflow executions and their results.' }
])

const activeTab = useTabHash(new Set(navItems.map(i => i.value)))

const activeSection = computed(() => navItems.find(item => item.value === activeTab.value)!)

const workflowStats = computed(() =>
  workflow.value
    ? [
        { label: 'Runs', value: workflow.value.total_runs },
        { label: 'Steps', value: workflow.value.steps.length },
        {
          label: 'Status',
          value: workflow.value.is_active ? 'Active' : 'Inactive',
          color: workflow.value.is_active
            ? 'text-green-600 dark:text-green-400'
            : 'text-muted'
        }
      ]
    : []
)
</script>

<template>
  <div>
    <UDashboardPanel id="workflow-detail">
      <template #header>
        <UDashboardNavbar>
          <template #leading>
            <UDashboardSidebarCollapse />
          </template>

          <template #title>
            <div class="flex items-center gap-2.5">
              <UButton
                to="/workflows"
                icon="i-lucide-arrow-left"
                color="neutral"
                variant="ghost"
                size="xs"
              />
              <USeparator
                orientation="vertical"
                class="h-4"
              />
              <template v-if="workflow">
                <span class="text-sm font-semibold truncate">{{ workflow.name }}</span>
                <UBadge
                  :color="workflow.is_active ? 'success' : 'neutral'"
                  :variant="workflow.is_active ? 'subtle' : 'outline'"
                  size="xs"
                >
                  {{ workflow.is_active ? 'Active' : 'Inactive' }}
                </UBadge>
                <UBadge
                  color="neutral"
                  variant="outline"
                  size="xs"
                >
                  {{ workflow.steps.length }} {{ workflow.steps.length === 1 ? 'step' : 'steps' }}
                </UBadge>
              </template>
            </div>
          </template>

          <template #right>
            <UButton
              v-if="workflow"
              icon="i-lucide-trash-2"
              color="error"
              variant="ghost"
              size="xs"
              @click="deleteTarget = workflow"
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
          icon="i-lucide-git-branch"
          title="Workflow not found"
          description="This workflow may have been deleted."
          :actions="[
            { label: 'Back to Workflows', to: '/workflows', icon: 'i-lucide-arrow-left', color: 'neutral' as const, variant: 'outline' as const }
          ]"
        />

        <!-- Workflow detail -->
        <div v-else-if="workflow">
          <UPageHeader
            :title="workflow.name"
            :description="workflow.description ?? ''"
            :ui="{
              title: 'text-xl',
              description: 'text-sm mt-1',
              root: 'py-0 pb-6'
            }"
          />

          <!-- Mobile nav + slideover -->
          <AgentDetailSidebar
            :items="navItems"
            :active-tab="activeTab"
            :stats="workflowStats"
            @select="activeTab = $event"
          />

          <div class="rounded-xl border border-default bg-default overflow-hidden lg:mt-6">
            <div class="flex min-h-120">
              <!-- Desktop sidebar -->
              <div class="hidden lg:flex w-52 shrink-0 border-r border-default flex-col">
                <AgentDetailNav
                  :items="navItems"
                  :active-tab="activeTab"
                  :stats="workflowStats"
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
                  <WorkflowRunTab
                    v-if="activeTab === 'run'"
                    :workflow-id="workflowId"
                  />
                </KeepAlive>

                <KeepAlive>
                  <WorkflowForm
                    v-if="activeTab === 'config'"
                    :initial="workflow"
                    :loading="updateWorkflow.isPending.value"
                    @submit="onSave"
                  />
                </KeepAlive>

                <KeepAlive>
                  <WorkflowRunHistory
                    v-if="activeTab === 'runs'"
                    :workflow-id="workflowId"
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
      title="Delete Workflow"
      :description="`Are you sure you want to delete ${deleteTarget?.name}? This action cannot be undone.`"
      confirm-label="Delete"
      :loading="deleteWorkflow.isPending.value"
      @close="deleteTarget = undefined"
      @confirm="confirmDelete"
    />
  </div>
</template>
