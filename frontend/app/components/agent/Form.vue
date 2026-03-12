<script setup lang="ts">
import type { AgentOut } from '~/types/agent'
import { agentSchema, type AgentForm } from '~/validations/agent'
import { useActiveToolsQuery } from '~/queries/useTools'

const props = defineProps<{
  initial?: Partial<AgentOut>
  loading?: boolean
}>()

const emit = defineEmits<{
  submit: [data: AgentForm]
}>()

const form = reactive<AgentForm>({
  name: props.initial?.name ?? '',
  description: props.initial?.description ?? '',
  system_prompt: props.initial?.system_prompt ?? '',
  model_preference: props.initial?.model_preference ?? 'auto',
  tools: props.initial?.tools ?? ['web_search'],
  max_steps: props.initial?.max_steps ?? 10,
  max_budget: props.initial?.max_budget ?? 0.50,
  is_public: props.initial?.is_public ?? false
})

// Load tools from API, fallback to hardcoded constants
const { data: toolsData } = useActiveToolsQuery()

const toolItems = computed(() => {
  const apiTools = toolsData.value?.data
  if (apiTools?.length) {
    return apiTools.map(t => ({
      label: t.display_name,
      description: t.description,
      value: t.name
    }))
  }
  return AVAILABLE_TOOLS.map(t => ({
    label: t.label,
    description: t.description,
    value: t.value
  }))
})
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
      <UTextarea
        v-model="form.system_prompt"
        placeholder="You are a helpful assistant that..."
        :rows="6"
        class="w-full text-sm"
      />
    </UFormField>

    <UFormField
      label="Model"
      name="model_preference"
    >
      <USelect
        v-model="form.model_preference"
        :items="MODEL_OPTIONS"
        value-key="value"
        label-key="label"
        class="w-full"
      />
    </UFormField>

    <UFormField
      label="Tools"
      name="tools"
    >
      <UCheckboxGroup
        v-model="form.tools"
        :items="toolItems"
        variant="card"
      />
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
        type="submit"
        :loading="loading"
      >
        Save Agent
      </UButton>
    </div>
  </UForm>
</template>
