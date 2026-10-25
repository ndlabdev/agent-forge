<script setup lang="ts">
import type { CollaborationConfigForm } from '~/validations/collaboration'
import { collaborationConfigSchema } from '~/validations/collaboration'
import { useAgentQuery, useUpdateAgentMutation, useAgentsQuery } from '~/queries/useAgents'
import { getErrorMessage } from '~/utils/error'

const props = defineProps<{ agentId: string }>()

const toast = useToast()
const { data: agentData } = useAgentQuery(() => props.agentId)
const updateAgent = useUpdateAgentMutation(() => props.agentId)
const agent = computed(() => agentData.value?.data)
// Agents it may hand work to are of its own space (backend core/agent_access.delegable):
// an organization's agent, its organization's; a personal one, your own.
const space = computed(() => agent.value?.org_id ?? 'personal')
const { data: agentsData } = useAgentsQuery(computed(() => ({ space: space.value })))

const config = reactive<CollaborationConfigForm>({
  enabled: false,
  allowed_agent_ids: [],
  pattern: 'sequential'
})

// Names of the agents it lists (those picked are remembered as they are picked).
const picked = reactive<Record<string, string>>({})
function agentName(id: string): string {
  return picked[id] ?? (agentsData.value?.pages.flatMap(p => p.data) ?? []).find(a => a.id === id)?.name ?? id
}

const newAgentId = ref('')
const hasOthers = computed(() => (agentsData.value?.pages.flatMap(p => p.data) ?? []).some(a => a.id !== props.agentId))

watch(() => agent.value?.collaboration_config, (cc) => {
  if (cc) {
    config.enabled = cc.enabled ?? false
    config.allowed_agent_ids = [...(cc.allowed_agent_ids ?? [])]
    config.pattern = cc.pattern ?? 'sequential'
  }
}, { immediate: true })

function addAgent() {
  const id = newAgentId.value
  if (id === props.agentId) {
    toast.add({ title: 'An agent can\'t hand work to itself', color: 'warning' })
    newAgentId.value = ''
    return
  }
  if (id && !config.allowed_agent_ids.includes(id)) {
    config.allowed_agent_ids.push(id)
    newAgentId.value = ''
  }
}

function removeAgent(id: string) {
  config.allowed_agent_ids = config.allowed_agent_ids.filter(a => a !== id)
}

async function onSubmit() {
  try {
    await updateAgent.mutateAsync({ collaboration_config: { ...config } })
    toast.add({ title: 'Collaboration settings saved', color: 'success' })
  } catch (err: unknown) {
    toast.add({ title: 'Failed to save', description: getErrorMessage(err), color: 'error' })
  }
}
</script>

<template>
  <div class="rounded-xl border border-default bg-default p-5 sm:p-6 space-y-5">
    <div class="flex items-center gap-3">
      <div class="flex items-center justify-center size-10 rounded-xl bg-violet-100 dark:bg-violet-900/30">
        <UIcon
          name="i-lucide-users"
          class="size-5 text-violet-600 dark:text-violet-400"
        />
      </div>
      <div>
        <p class="text-sm font-semibold">
          Agent Collaboration
        </p>
        <p class="text-xs text-muted mt-0.5">
          Let this agent delegate sub-tasks to other agents and use their results.
        </p>
      </div>
    </div>

    <UForm
      :schema="collaborationConfigSchema"
      :state="config"
      @submit="onSubmit"
    >
      <!-- Enable toggle -->
      <div class="flex items-center gap-3 mb-4">
        <USwitch
          v-model="config.enabled"
          aria-label="Let it delegate to other agents"
        />
        <span class="text-sm">{{ config.enabled ? 'Enabled' : 'Disabled' }}</span>
      </div>

      <template v-if="config.enabled">
        <UFormField
          name="allowed_agent_ids"
          class="mb-4"
        >
          <div class="space-y-2">
            <p class="text-xs font-semibold">
              Allowed collaborators
            </p>

            <div
              v-if="config.allowed_agent_ids.length"
              class="flex flex-wrap gap-1.5"
            >
              <UBadge
                v-for="id in config.allowed_agent_ids"
                :key="id"
                color="primary"
                variant="subtle"
                size="sm"
                class="gap-1"
              >
                {{ agentName(id) }}
                <UButton
                  icon="i-lucide-x"
                  size="xs"
                  variant="ghost"
                  color="neutral"
                  class="size-3.5 p-0"
                  @click="removeAgent(id)"
                />
              </UBadge>
            </div>

            <div class="flex gap-2">
              <AgentSelectMenu
                v-model="newAgentId"
                :space="space"
                placeholder="Select an agent..."
                class="flex-1"
                @select="(id: string, name: string) => picked[id] = name"
              />
              <UButton
                icon="i-lucide-plus"
                size="sm"
                variant="outline"
                :disabled="!newAgentId"
                @click="addAgent"
              />
            </div>

            <p
              v-if="!hasOthers"
              class="text-xs text-muted"
            >
              {{ space === 'personal'
                ? 'You have no other agents to delegate to. Create another agent first.'
                : 'No other agent of the organization you can use. An admin can share one with you.' }}
            </p>
            <p
              v-else
              class="text-xs text-muted"
            >
              Sub-agents run as independent runs (own credits) and can't require approval.
              Delegation is limited in depth and total runs to control cost.
            </p>
          </div>
        </UFormField>
      </template>

      <div class="flex justify-end">
        <UButton
          type="submit"
          label="Save collaboration"
          icon="i-lucide-check"
          size="sm"
          :loading="updateAgent.isPending.value"
        />
      </div>
    </UForm>
  </div>
</template>
