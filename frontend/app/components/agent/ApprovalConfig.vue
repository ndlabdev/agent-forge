<script setup lang="ts">
import type { ApprovalConfigForm } from '~/validations/approval'
import { approvalConfigSchema } from '~/validations/approval'
import { useAgentQuery, useUpdateAgentMutation } from '~/queries/useAgents'
import { getErrorMessage } from '~/utils/error'
import { APPROVAL_TIMEOUT_OPTIONS } from '~/utils/constants'

const props = defineProps<{ agentId: string }>()

const toast = useToast()
const { data: agentData } = useAgentQuery(() => props.agentId)
const updateAgent = useUpdateAgentMutation(() => props.agentId)

const agent = computed(() => agentData.value?.data)

const config = reactive<ApprovalConfigForm>({
  enabled: false,
  tools: [],
  timeout_seconds: 300
})

// The agent's own tools are the only ones there is anything to ask about.
const availableTools = computed(() => agent.value?.tools ?? [])

watch(() => agent.value?.approval_config, (ac) => {
  if (ac) {
    config.tools = [...(ac.tools ?? [])]
    config.timeout_seconds = ac.timeout_seconds ?? 300
  }
}, { immediate: true })

function toggle(tool: string, on: boolean) {
  config.tools = on ? [...config.tools.filter(t => t !== tool), tool] : config.tools.filter(t => t !== tool)
}

// Ticking a tool is the setting: there is no separate switch to forget.
const asked = computed(() => config.tools.filter(t => availableTools.value.includes(t)))

async function onSubmit() {
  try {
    await updateAgent.mutateAsync({ approval_config: { ...config, tools: asked.value, enabled: asked.value.length > 0 } })
    toast.add({ title: 'Approval settings saved', color: 'success' })
  } catch (err: unknown) {
    toast.add({ title: 'Failed to save', description: getErrorMessage(err), color: 'error' })
  }
}
</script>

<template>
  <div class="rounded-xl border border-default bg-default p-5 sm:p-6 space-y-5">
    <div class="flex items-center gap-3">
      <div class="flex items-center justify-center size-10 rounded-xl bg-orange-100 dark:bg-orange-900/30">
        <UIcon
          name="i-lucide-shield-check"
          class="size-5 text-orange-600 dark:text-orange-400"
        />
      </div>
      <div>
        <p class="text-sm font-semibold">
          Ask before using a tool
        </p>
        <p class="text-xs text-muted mt-0.5">
          The agent pauses and asks you before it uses a tool you tick here — for tools that send, pay or delete.
        </p>
      </div>
    </div>

    <p
      v-if="!availableTools.length"
      class="text-sm text-muted"
      data-testid="approval-no-tools"
    >
      This agent has no tools, so there is nothing to ask about. Add tools to it above first.
    </p>

    <UForm
      v-else
      :schema="approvalConfigSchema"
      :state="config"
      @submit="onSubmit"
    >
      <div
        class="grid gap-2 sm:grid-cols-2 mb-4"
        data-testid="approval-tools"
      >
        <UCheckbox
          v-for="tool in availableTools"
          :key="tool"
          :model-value="asked.includes(tool)"
          :label="tool"
          :ui="{ label: 'font-mono text-xs' }"
          @update:model-value="toggle(tool, $event === true)"
        />
      </div>

      <template v-if="asked.length">
        <UFormField
          label="If nobody answers in"
          name="timeout_seconds"
          help="The tool is then not used, and the agent goes on without it."
          class="mb-4"
        >
          <USelect
            v-model.number="config.timeout_seconds"
            :items="APPROVAL_TIMEOUT_OPTIONS"
            size="sm"
            class="w-48"
          />
        </UFormField>
        <p class="text-xs text-muted mb-4">
          While a tool is ticked, this agent can't be a step of another agent, run in a batch, or be called over MCP / A2A — nobody is there to answer. To pause between the steps of an agent with steps, add an “Ask me to approve” step there instead.
        </p>
      </template>

      <div class="flex justify-end">
        <UButton
          type="submit"
          label="Save approvals"
          icon="i-lucide-check"
          size="sm"
          :loading="updateAgent.isPending.value"
        />
      </div>
    </UForm>
  </div>
</template>
