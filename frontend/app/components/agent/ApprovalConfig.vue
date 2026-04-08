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

const newTool = ref('')
const availableTools = computed(() => agent.value?.tools ?? [])
const addableTools = computed(() =>
  availableTools.value.filter(t => !config.tools.includes(t))
)

watch(() => agent.value?.approval_config, (ac) => {
  if (ac) {
    config.enabled = ac.enabled ?? false
    config.tools = [...(ac.tools ?? [])]
    config.timeout_seconds = ac.timeout_seconds ?? 300
  }
}, { immediate: true })

function addTool() {
  const t = newTool.value.trim()
  if (t && !config.tools.includes(t)) {
    config.tools.push(t)
    newTool.value = ''
  }
}

function removeTool(tool: string) {
  config.tools = config.tools.filter(t => t !== tool)
}

async function onSubmit() {
  try {
    await updateAgent.mutateAsync({ approval_config: { ...config } })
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
          Approval Workflow
        </p>
        <p class="text-xs text-muted mt-0.5">
          Require manual approval before executing sensitive tools.
        </p>
      </div>
    </div>

    <UForm
      :schema="approvalConfigSchema"
      :state="config"
      @submit="onSubmit"
    >
      <!-- Enable toggle -->
      <div class="flex items-center gap-3 mb-4">
        <USwitch v-model="config.enabled" />
        <span class="text-sm">{{ config.enabled ? 'Enabled' : 'Disabled' }}</span>
      </div>

      <template v-if="config.enabled">
        <!-- Tools requiring approval -->
        <div class="space-y-2 mb-4">
          <p class="text-xs font-semibold">
            Tools requiring approval
          </p>

          <div
            v-if="config.tools.length"
            class="flex flex-wrap gap-1.5"
          >
            <UBadge
              v-for="tool in config.tools"
              :key="tool"
              color="warning"
              variant="subtle"
              size="sm"
              class="gap-1"
            >
              {{ tool }}
              <UButton
                icon="i-lucide-x"
                size="xs"
                variant="ghost"
                color="neutral"
                class="size-3.5 p-0"
                @click="removeTool(tool)"
              />
            </UBadge>
          </div>

          <div class="flex gap-2">
            <USelect
              v-model="newTool"
              :items="addableTools.map(t => ({ value: t, label: t }))"
              placeholder="Select a tool..."
              class="flex-1"
              size="sm"
            />
            <UButton
              icon="i-lucide-plus"
              size="sm"
              variant="outline"
              :disabled="!newTool"
              @click="addTool"
            />
          </div>

          <p
            v-if="!availableTools.length"
            class="text-xs text-muted"
          >
            No tools configured for this agent. Add tools in the Configuration tab first.
          </p>
        </div>

        <!-- Timeout -->
        <UFormField
          label="Approval timeout"
          name="timeout_seconds"
          class="mb-4"
        >
          <USelect
            v-model.number="config.timeout_seconds"
            :items="APPROVAL_TIMEOUT_OPTIONS"
            size="sm"
            class="w-48"
          />
        </UFormField>
      </template>

      <div class="flex justify-end">
        <UButton
          type="submit"
          label="Save"
          icon="i-lucide-check"
          size="sm"
          :loading="updateAgent.isPending.value"
        />
      </div>
    </UForm>
  </div>
</template>
