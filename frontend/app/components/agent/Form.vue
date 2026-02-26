<script setup lang="ts">
import * as v from 'valibot'
import type { AgentOut, AgentCreate } from '~/types/agent'

const props = defineProps<{
  initial?: Partial<AgentOut>
  loading?: boolean
}>()

const emit = defineEmits<{
  submit: [data: AgentCreate]
}>()

const schema = v.object({
  name: v.pipe(v.string(), v.minLength(1, 'Name is required')),
  description: v.string(),
  system_prompt: v.pipe(v.string(), v.minLength(10, 'System prompt must be at least 10 characters')),
  model_preference: v.string(),
  tools: v.array(v.string()),
  max_steps: v.pipe(v.number(), v.minValue(1), v.maxValue(15)),
  max_budget: v.pipe(v.number(), v.minValue(1), v.maxValue(100)),
  is_public: v.boolean()
})

const form = reactive<AgentCreate>({
  name: props.initial?.name ?? '',
  description: props.initial?.description ?? '',
  system_prompt: props.initial?.system_prompt ?? '',
  model_preference: props.initial?.model_preference ?? 'auto',
  tools: props.initial?.tools ?? ['web_search'],
  max_steps: props.initial?.max_steps ?? 10,
  max_budget: props.initial?.max_budget ?? 5,
  is_public: props.initial?.is_public ?? false
})

function toggleTool(tool: string) {
  const idx = form.tools.indexOf(tool)
  if (idx === -1) form.tools.push(tool)
  else form.tools.splice(idx, 1)
}
</script>

<template>
  <UForm :schema="schema" :state="form" class="space-y-5" @submit="emit('submit', { ...form })">
    <UFormField label="Agent Name" name="name" required>
      <UInput v-model="form.name" placeholder="My Research Agent" class="w-full" />
    </UFormField>

    <UFormField label="Description" name="description">
      <UTextarea
        v-model="form.description"
        placeholder="What does this agent do?"
        :rows="2"
        class="w-full"
      />
    </UFormField>

    <UFormField label="System Prompt" name="system_prompt" required>
      <UTextarea
        v-model="form.system_prompt"
        placeholder="You are a helpful assistant that..."
        :rows="6"
        class="w-full font-mono text-sm"
      />
    </UFormField>

    <UFormField label="Model" name="model_preference">
      <USelect
        v-model="form.model_preference"
        :items="MODEL_OPTIONS"
        value-key="value"
        label-key="label"
        class="w-full"
      />
    </UFormField>

    <UFormField label="Tools" name="tools">
      <div class="space-y-2">
        <label
          v-for="tool in AVAILABLE_TOOLS"
          :key="tool.value"
          class="flex items-start gap-3 p-3 rounded-lg border border-gray-200 dark:border-gray-700 cursor-pointer hover:bg-gray-50 dark:hover:bg-gray-800 transition-colors"
          :class="{ 'border-primary bg-primary-50 dark:bg-primary-950': form.tools.includes(tool.value) }"
        >
          <UCheckbox
            :model-value="form.tools.includes(tool.value)"
            class="mt-0.5"
            @update:model-value="toggleTool(tool.value)"
          />
          <div>
            <p class="text-sm font-medium">{{ tool.label }}</p>
            <p class="text-xs text-muted">{{ tool.description }}</p>
          </div>
        </label>
      </div>
    </UFormField>

    <div class="grid grid-cols-2 gap-4">
      <UFormField label="Max Steps" name="max_steps">
        <UInput v-model.number="form.max_steps" type="number" :min="1" :max="15" class="w-full" />
      </UFormField>
      <UFormField label="Max Budget (credits)" name="max_budget">
        <UInput v-model.number="form.max_budget" type="number" :min="1" :max="100" class="w-full" />
      </UFormField>
    </div>

    <UFormField label="Visibility" name="is_public">
      <div class="flex items-center gap-3">
        <USwitch v-model="form.is_public" />
        <span class="text-sm">{{ form.is_public ? 'Public' : 'Private' }}</span>
      </div>
    </UFormField>

    <div class="flex justify-end gap-3 pt-2">
      <UButton color="neutral" variant="outline" @click="$router.back()">
        Cancel
      </UButton>
      <UButton type="submit" :loading="loading">
        Save Agent
      </UButton>
    </div>
  </UForm>
</template>
