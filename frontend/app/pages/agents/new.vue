<script setup lang="ts">
import type { AgentForm } from '~/validations/agent'
import type { AgentStepsData } from '~/validations/pipeline'
import type { AgentTemplateOut } from '~/types/agent-template'
import { useCreateAgentMutation } from '~/queries/useAgents'

definePageMeta({ middleware: 'auth' })

const toast = useToast()
const createAgent = useCreateAgentMutation()

const route = useRoute()

const selectedTemplate = ref<AgentTemplateOut | null>(null)
const showForm = ref(route.query.scratch === '1')
// An agent with steps: other agents run one after another instead of one prompt.
const withSteps = ref(route.query.steps === '1')

function onStartWithSteps() {
  selectedTemplate.value = null
  withSteps.value = true
}

async function onCreateWithSteps(data: AgentStepsData) {
  try {
    const res = await createAgent.mutateAsync({
      name: data.name,
      description: data.description || undefined,
      is_public: data.is_public,
      pipeline: data.steps.map((s, idx) => ({ step_number: idx + 1, ...s }))
    })
    toast.add({ title: 'Agent created', color: 'success' })
    await navigateTo(`/agents/${res.data.id}`)
  } catch (err: unknown) {
    const msg = getErrorMessage(err, 'Failed to create agent.')
    toast.add({ title: 'Error', description: msg, color: 'error' })
  }
}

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
  withSteps.value = false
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
        <!-- An agent with steps -->
        <template v-if="withSteps">
          <UButton
            icon="i-lucide-arrow-left"
            color="neutral"
            variant="ghost"
            size="sm"
            class="mb-4"
            @click="onBackToTemplates"
          >
            Back
          </UButton>
          <p class="text-sm text-muted mb-4">
            This agent runs your other agents step by step: each step gives one of them a task, and can use the results of the steps before it.
          </p>
          <AgentStepsForm
            name-label="Agent name"
            name-placeholder="Launch announcement"
            submit-label="Create agent"
            :loading="createAgent.isPending.value"
            @submit="onCreateWithSteps"
          />
        </template>

        <!-- Template Gallery -->
        <template v-else-if="!showForm">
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
            <UButton
              icon="i-lucide-list-checks"
              color="neutral"
              variant="outline"
              class="ml-2"
              data-testid="new-agent-with-steps"
              @click="onStartWithSteps"
            >
              Agent with steps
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
