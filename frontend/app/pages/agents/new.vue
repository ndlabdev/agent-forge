<script setup lang="ts">
import type { AgentForm } from '~/validations/agent'
import { useCreateAgentMutation } from '~/queries/useAgents'

definePageMeta({ middleware: 'auth' })

const toast = useToast()
const createAgent = useCreateAgentMutation()

async function onCreate(data: AgentForm) {
  try {
    await createAgent.mutateAsync(data)
    toast.add({ title: 'Agent created', color: 'success' })
    await navigateTo('/agents')
  } catch (err: unknown) {
    const msg = (err as { data?: { error?: { message?: string } } })?.data?.error?.message
      ?? 'Failed to create agent.'
    toast.add({ title: 'Error', description: msg, color: 'error' })
  }
}
</script>

<template>
  <UDashboardPanel id="agents-new">
    <template #header>
      <UDashboardNavbar title="New Agent">
        <template #leading>
          <UDashboardSidebarCollapse />
        </template>
      </UDashboardNavbar>
    </template>

    <template #body>
      <div class="max-w-2xl">
        <AgentForm
          :loading="createAgent.isPending.value"
          @submit="onCreate"
        />
      </div>
    </template>
  </UDashboardPanel>
</template>
