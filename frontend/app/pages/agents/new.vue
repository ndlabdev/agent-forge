<script setup lang="ts">
import type { AgentForm } from '~/validations/agent'
import type { AgentTemplateOut } from '~/types/agent-template'
import { useCreateAgentMutation } from '~/queries/useAgents'

definePageMeta({ middleware: 'auth' })

const toast = useToast()
const createAgent = useCreateAgentMutation()

const route = useRoute()

const selectedTemplate = ref<AgentTemplateOut | null>(null)
const showForm = ref(route.query.scratch === '1')

function onSelectTemplate(template: AgentTemplateOut) {
  selectedTemplate.value = template
  showForm.value = true
}

function onStartFromScratch() {
  selectedTemplate.value = null
  showForm.value = true
}

function onBackToTemplates() {
  selectedTemplate.value = null
  showForm.value = false
}

async function onCreate(data: AgentForm) {
  try {
    await createAgent.mutateAsync(data)
    toast.add({ title: 'Agent created', color: 'success' })
    await navigateTo('/agents')
  } catch (err: unknown) {
    const msg = getErrorMessage(err, 'Failed to create agent.')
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
        <!-- Template Gallery -->
        <template v-if="!showForm">
          <AgentTemplateGallery @select="onSelectTemplate" />

          <div class="mt-6 pt-6 border-t border-default">
            <UButton
              icon="i-lucide-plus"
              color="neutral"
              variant="outline"
              @click="onStartFromScratch"
            >
              Start from scratch
            </UButton>
          </div>
        </template>

        <!-- Agent Form -->
        <template v-else>
          <UButton
            icon="i-lucide-arrow-left"
            color="neutral"
            variant="ghost"
            size="sm"
            class="mb-4"
            @click="onBackToTemplates"
          >
            Back to templates
          </UButton>

          <AgentForm
            :key="selectedTemplate?.id ?? 'scratch'"
            :initial="selectedTemplate ?? undefined"
            :loading="createAgent.isPending.value"
            @submit="onCreate"
          />
        </template>
      </div>
    </template>
  </UDashboardPanel>
</template>
