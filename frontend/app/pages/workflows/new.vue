<script setup lang="ts">
import type { WorkflowForm } from '~/validations/workflow'
import { useCreateWorkflowMutation } from '~/queries/useWorkflows'

definePageMeta({ middleware: 'auth' })

const toast = useToast()
const createWorkflow = useCreateWorkflowMutation()

async function onSubmit(data: WorkflowForm) {
  try {
    const steps = data.steps.map((s, idx) => ({
      step_number: idx + 1,
      agent_id: s.agent_id,
      task_template: s.task_template,
      on_error: s.on_error
    }))
    const res = await createWorkflow.mutateAsync({
      name: data.name,
      description: data.description || undefined,
      steps
    })
    toast.add({ title: 'Workflow created', color: 'success' })
    await navigateTo(`/workflows/${res.data.id}`)
  } catch (err: unknown) {
    const msg = getErrorMessage(err, 'Failed to create workflow.')
    toast.add({ title: 'Error', description: msg, color: 'error' })
  }
}
</script>

<template>
  <UDashboardPanel id="workflow-new">
    <template #header>
      <UDashboardNavbar title="New Workflow">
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
      <div class="max-w-2xl">
        <WorkflowForm
          :loading="createWorkflow.isPending.value"
          @submit="onSubmit"
        />
      </div>
    </template>
  </UDashboardPanel>
</template>
