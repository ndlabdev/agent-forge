<script setup lang="ts">
import type { WorkflowOut } from '~/types/workflow'
import type { AgentOut } from '~/types/agent'
import { workflowSchema, type WorkflowForm } from '~/validations/workflow'
import { useAgentsQuery } from '~/queries/useAgents'

const props = defineProps<{
  initial?: Partial<WorkflowOut>
  loading?: boolean
}>()

const emit = defineEmits<{
  submit: [data: WorkflowForm]
}>()

const { data: agentsData } = useAgentsQuery()

const agents = computed<AgentOut[]>(() => {
  if (!agentsData.value?.pages) return []
  return agentsData.value.pages.flatMap(p => p.data)
})

const agentOptions = computed(() =>
  agents.value.map(a => ({ label: a.name, value: a.id }))
)

const form = reactive<WorkflowForm>({
  name: props.initial?.name ?? '',
  description: props.initial?.description ?? '',
  steps: props.initial?.steps?.map(s => ({
    agent_id: s.agent_id,
    task_template: s.task_template,
    on_error: s.on_error
  })) ?? [{ agent_id: '', task_template: '', on_error: 'stop' as const }]
})

function addStep() {
  form.steps.push({ agent_id: '', task_template: '', on_error: 'stop' })
}

function removeStep(idx: number) {
  if (form.steps.length <= 1) return
  form.steps.splice(idx, 1)
}

function moveStep(idx: number, dir: -1 | 1) {
  const target = idx + dir
  if (target < 0 || target >= form.steps.length) return
  const temp = form.steps[idx]!
  form.steps[idx] = form.steps[target]!
  form.steps[target] = temp
}
</script>

<template>
  <UForm
    :schema="workflowSchema"
    :state="form"
    class="space-y-5"
    @submit="emit('submit', { ...form })"
  >
    <UFormField
      label="Workflow Name"
      name="name"
      required
    >
      <UInput
        v-model="form.name"
        placeholder="Research & Summarize Pipeline"
        class="w-full"
      />
    </UFormField>

    <UFormField
      label="Description"
      name="description"
    >
      <UTextarea
        v-model="form.description"
        placeholder="What does this workflow do?"
        :rows="2"
        class="w-full"
      />
    </UFormField>

    <!-- Steps -->
    <div class="space-y-3">
      <div class="flex items-center justify-between">
        <label class="text-sm font-medium">Steps</label>
        <UButton
          icon="i-lucide-plus"
          size="xs"
          variant="outline"
          color="neutral"
          :disabled="form.steps.length >= 20"
          @click="addStep"
        >
          Add Step
        </UButton>
      </div>

      <div
        v-for="(step, idx) in form.steps"
        :key="idx"
        class="rounded-xl border border-gray-200 dark:border-gray-800 bg-gray-50 dark:bg-gray-800/30 p-4 space-y-3"
      >
        <div class="flex items-center justify-between">
          <span class="text-xs font-semibold text-muted">Step {{ idx + 1 }}</span>
          <div class="flex items-center gap-1">
            <UButton
              icon="i-lucide-chevron-up"
              size="xs"
              variant="ghost"
              color="neutral"
              :disabled="idx === 0"
              @click="moveStep(idx, -1)"
            />
            <UButton
              icon="i-lucide-chevron-down"
              size="xs"
              variant="ghost"
              color="neutral"
              :disabled="idx === form.steps.length - 1"
              @click="moveStep(idx, 1)"
            />
            <UButton
              icon="i-lucide-trash-2"
              size="xs"
              variant="ghost"
              color="error"
              :disabled="form.steps.length <= 1"
              @click="removeStep(idx)"
            />
          </div>
        </div>

        <UFormField
          :label="`Agent`"
          :name="`steps.${idx}.agent_id`"
          required
        >
          <USelect
            v-model="step.agent_id"
            :items="agentOptions"
            value-key="value"
            label-key="label"
            placeholder="Select an agent"
            class="w-full"
          />
        </UFormField>

        <UFormField
          :label="`Task Template`"
          :name="`steps.${idx}.task_template`"
          required
        >
          <UTextarea
            v-model="step.task_template"
            placeholder="Use {{input}} for workflow input, {{step_1.result}} for previous step results"
            :rows="3"
            class="w-full text-sm"
          />
        </UFormField>

        <UFormField
          :label="`On Error`"
          :name="`steps.${idx}.on_error`"
        >
          <USelect
            v-model="step.on_error"
            :items="[
              { label: 'Stop workflow', value: 'stop' },
              { label: 'Skip and continue', value: 'skip' }
            ]"
            value-key="value"
            label-key="label"
            class="w-full"
          />
        </UFormField>
      </div>

      <p class="text-xs text-muted">
        Use
        <code
          class="px-1 py-0.5 rounded bg-gray-100 dark:bg-gray-800"
          v-text="'{{input}}'"
        />
        to reference the workflow input, and
        <code
          class="px-1 py-0.5 rounded bg-gray-100 dark:bg-gray-800"
          v-text="'{{step_N.result}}'"
        />
        to reference a previous step's output.
      </p>
    </div>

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
        Save Workflow
      </UButton>
    </div>
  </UForm>
</template>
