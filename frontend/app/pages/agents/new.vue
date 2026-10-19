<script setup lang="ts">
import type { AgentForm } from '~/validations/agent'
import type { AgentStepsData } from '~/types/pipeline'
import { toPayloadStep } from '~/utils/pipelineRefs'
import { STEP_RECIPES, type StepRecipe } from '~/utils/stepRecipes'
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

// …started from a recipe (its shape filled in, the agents left to choose) or from nothing.
const recipe = ref<StepRecipe | 'blank' | null>(null)

function onStartWithSteps() {
  selectedTemplate.value = null
  withSteps.value = true
  recipe.value = null
}

async function onCreateWithSteps(data: AgentStepsData) {
  try {
    const res = await createAgent.mutateAsync({
      name: data.name,
      description: data.description || undefined,
      is_public: data.is_public,
      pipeline: data.steps.map(toPayloadStep),
      ...(data.org_agent ? { org_agent: true } : {})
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
  // From the steps form, back is to the recipes; from the recipes, to the start.
  if (withSteps.value && recipe.value) {
    recipe.value = null
    return
  }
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
          <!-- Where to start from -->
          <div
            v-if="!recipe"
            class="grid gap-3 sm:grid-cols-2"
            data-testid="step-recipes"
          >
            <button
              v-for="option in STEP_RECIPES"
              :key="option.key"
              type="button"
              class="flex items-start gap-3 rounded-xl border border-default p-4 text-left hover:bg-elevated/60 transition-colors"
              @click="recipe = option"
            >
              <UIcon
                :name="option.icon"
                class="size-5 text-primary mt-0.5 shrink-0"
              />
              <span>
                <span class="block text-sm font-semibold">{{ option.label }}</span>
                <span class="block text-xs text-muted mt-1">{{ option.description }}</span>
              </span>
            </button>
            <button
              type="button"
              class="flex items-start gap-3 rounded-xl border border-dashed border-default p-4 text-left hover:bg-elevated/60 transition-colors"
              @click="recipe = 'blank'"
            >
              <UIcon
                name="i-lucide-plus"
                class="size-5 text-muted mt-0.5 shrink-0"
              />
              <span>
                <span class="block text-sm font-semibold">Start with one step</span>
                <span class="block text-xs text-muted mt-1">Add the steps yourself.</span>
              </span>
            </button>
          </div>

          <AgentStepsForm
            v-else
            :key="recipe === 'blank' ? 'blank' : recipe.key"
            :initial="recipe === 'blank' ? undefined : { steps: recipe.steps }"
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
