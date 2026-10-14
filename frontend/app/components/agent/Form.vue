<script setup lang="ts">
import type { AgentOut } from '~/types/agent'
import { agentSchema, type AgentForm } from '~/validations/agent'
import type { AgentDraft } from '~/types/eval'
import { useUserQuery } from '~/queries/useUser'

const props = defineProps<{
  initial?: Partial<AgentOut>
  loading?: boolean
  isEdit?: boolean
  // Offer to run a test suite with the form's settings before saving them.
  testable?: boolean
}>()

const emit = defineEmits<{
  submit: [data: AgentForm]
  test: [draft: AgentDraft]
}>()

// The settings that change the agent's answers, as they are in the form.
function onTest() {
  emit('test', {
    system_prompt: form.system_prompt,
    model_preference: form.model_preference,
    tools: [...form.tools],
    max_steps: form.max_steps,
    max_budget: form.max_budget
  })
}

const { data: userData } = useUserQuery()
const isInOrg = computed(() => !!userData.value?.data?.active_org_id)

const form = reactive<AgentForm>({
  name: props.initial?.name ?? '',
  description: props.initial?.description ?? '',
  system_prompt: props.initial?.system_prompt ?? '',
  model_preference: props.initial?.model_preference ?? 'auto',
  tools: props.initial?.tools ?? ['web_search'],
  max_steps: props.initial?.max_steps ?? 10,
  max_budget: props.initial?.max_budget ?? 0.50,
  is_public: props.initial?.is_public ?? false,
  org_agent: false
})

// Load AI models from API
const { modelOptions } = useAIModelMaps()
</script>

<template>
  <UForm
    :schema="agentSchema"
    :state="form"
    class="space-y-5"
    @submit="emit('submit', { ...form })"
  >
    <UFormField
      label="Agent Name"
      name="name"
      required
    >
      <UInput
        v-model="form.name"
        placeholder="My Research Agent"
        class="w-full"
      />
    </UFormField>

    <UFormField
      label="Description"
      name="description"
    >
      <UTextarea
        v-model="form.description"
        placeholder="What does this agent do?"
        :rows="2"
        class="w-full"
      />
    </UFormField>

    <UFormField
      label="System Prompt"
      name="system_prompt"
      required
    >
      <AgentSystemPromptEditor v-model="form.system_prompt" />
    </UFormField>

    <UFormField
      label="Model"
      name="model_preference"
    >
      <USelect
        v-model="form.model_preference"
        :items="modelOptions"
        value-key="value"
        label-key="label"
        class="w-full"
      />
    </UFormField>

    <UFormField
      label="Tools"
      name="tools"
    >
      <AgentToolPicker v-model="form.tools" />
    </UFormField>

    <div class="grid grid-cols-2 gap-4">
      <UFormField
        label="Max Steps"
        name="max_steps"
      >
        <UInput
          v-model.number="form.max_steps"
          type="number"
          :min="1"
          :max="50"
          class="w-full"
        />
      </UFormField>
      <UFormField
        label="Max Budget ($)"
        name="max_budget"
      >
        <UInput
          v-model.number="form.max_budget"
          type="number"
          :min="0.01"
          :max="10"
          :step="0.01"
          class="w-full"
        />
      </UFormField>
    </div>

    <UFormField
      v-if="isInOrg && !isEdit"
      label="Organization Agent"
      name="org_agent"
      description="Organization agents can be shared with team members"
    >
      <div class="flex items-center gap-3">
        <USwitch v-model="form.org_agent" />
        <span class="text-sm">{{ form.org_agent ? 'Organization' : 'Personal' }}</span>
      </div>
    </UFormField>

    <UFormField
      label="Visibility"
      name="is_public"
    >
      <div class="flex items-center gap-3">
        <USwitch v-model="form.is_public" />
        <span class="text-sm">{{ form.is_public ? 'Public' : 'Private' }}</span>
      </div>
    </UFormField>

    <div class="flex justify-end gap-3 pt-2">
      <UButton
        color="neutral"
        variant="outline"
        @click="$router.back()"
      >
        Cancel
      </UButton>
      <UButton
        v-if="testable"
        color="neutral"
        variant="soft"
        icon="i-lucide-flask-conical"
        :disabled="!form.system_prompt.trim()"
        data-testid="agent-test-draft"
        @click="onTest"
      >
        Test before saving
      </UButton>
      <UButton
        type="submit"
        :loading="loading"
      >
        Save Agent
      </UButton>
    </div>
  </UForm>
</template>
