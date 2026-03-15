<script setup lang="ts">
import type { WorkflowOut } from '~/types/workflow'
import { workflowSchema, type WorkflowForm } from '~/validations/workflow'

const props = defineProps<{
  initial?: Partial<WorkflowOut>
  loading?: boolean
}>()

const emit = defineEmits<{
  submit: [data: WorkflowForm]
}>()

// Track agent names for pipeline preview (seeded from backend response)
const agentNameMap = reactive<Record<string, string>>(
  Object.fromEntries(
    props.initial?.steps?.filter(s => s.agent_name).map(s => [s.agent_id, s.agent_name!]) ?? []
  )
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

function getAgentName(agentId: string): string {
  return agentNameMap[agentId] ?? ''
}

function onAgentSelect(id: string, name: string) {
  agentNameMap[id] = name
}
</script>

<template>
  <UForm
    :schema="workflowSchema"
    :state="form"
    class="space-y-6"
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

    <!-- Steps pipeline -->
    <div class="space-y-4">
      <div class="flex items-center justify-between">
        <label class="text-sm font-medium">Pipeline Steps</label>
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

      <!-- Pipeline preview bar -->
      <div
        v-if="form.steps.length > 1"
        class="flex items-center gap-1.5 px-3 py-2 rounded-lg bg-elevated overflow-x-auto"
      >
        <template
          v-for="(step, idx) in form.steps"
          :key="idx"
        >
          <UIcon
            v-if="idx > 0"
            name="i-lucide-arrow-right"
            class="w-3.5 h-3.5 text-muted/50 shrink-0"
          />
          <span
            class="inline-flex items-center gap-1 px-2 py-0.5 rounded-md text-xs font-medium shrink-0"
            :class="step.agent_id ? 'bg-violet-100 dark:bg-violet-900/40 text-violet-700 dark:text-violet-300' : 'bg-default text-muted'"
          >
            <UIcon
              name="i-lucide-bot"
              class="w-3 h-3 shrink-0"
            />
            {{ step.agent_id ? getAgentName(step.agent_id) || 'Agent' : `Step ${idx + 1}` }}
          </span>
        </template>
      </div>

      <!-- Step cards -->
      <div class="relative space-y-0">
        <div
          v-for="(step, idx) in form.steps"
          :key="idx"
          class="relative"
        >
          <!-- Vertical connector -->
          <div
            v-if="idx > 0"
            class="flex justify-center py-1"
          >
            <div class="flex flex-col items-center">
              <div class="w-px h-3 bg-border" />
              <UIcon
                name="i-lucide-chevron-down"
                class="w-4 h-4 text-muted/60 -my-1"
              />
              <div class="w-px h-1 bg-border" />
            </div>
          </div>

          <!-- Step card -->
          <div class="rounded-xl border border-default bg-default p-4 space-y-3">
            <div class="flex items-center justify-between">
              <div class="flex items-center gap-2">
                <span class="flex items-center justify-center w-6 h-6 rounded-full bg-violet-100 dark:bg-violet-900/40 text-violet-700 dark:text-violet-300 text-xs font-bold">
                  {{ idx + 1 }}
                </span>
                <span class="text-xs font-semibold text-muted">
                  {{ step.agent_id ? getAgentName(step.agent_id) || 'Select agent' : 'Configure step' }}
                </span>
              </div>
              <div class="flex items-center gap-0.5">
                <UTooltip
                  arrow
                  text="Move up"
                >
                  <UButton
                    icon="i-lucide-chevron-up"
                    size="xs"
                    variant="ghost"
                    color="neutral"
                    :disabled="idx === 0"
                    @click="moveStep(idx, -1)"
                  />
                </UTooltip>
                <UTooltip
                  arrow
                  text="Move down"
                >
                  <UButton
                    icon="i-lucide-chevron-down"
                    size="xs"
                    variant="ghost"
                    color="neutral"
                    :disabled="idx === form.steps.length - 1"
                    @click="moveStep(idx, 1)"
                  />
                </UTooltip>
                <UTooltip
                  arrow
                  text="Remove step"
                >
                  <UButton
                    icon="i-lucide-trash-2"
                    size="xs"
                    variant="ghost"
                    color="error"
                    :disabled="form.steps.length <= 1"
                    @click="removeStep(idx)"
                  />
                </UTooltip>
              </div>
            </div>

            <UFormField
              label="Agent"
              :name="`steps.${idx}.agent_id`"
              required
            >
              <AgentSelectMenu
                v-model="step.agent_id"
                :default-label="agentNameMap[step.agent_id]"
                placeholder="Select an agent"
                class="w-full"
                @select="onAgentSelect"
              />
            </UFormField>

            <UFormField
              label="Task Template"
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
              label="On Error"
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
        </div>
      </div>

      <p class="text-xs text-muted">
        Use
        <code
          class="px-1 py-0.5 rounded bg-elevated"
          v-text="'{{input}}'"
        />
        to reference the workflow input, and
        <code
          class="px-1 py-0.5 rounded bg-elevated"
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
