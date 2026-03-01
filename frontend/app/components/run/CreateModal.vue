<script setup lang="ts">
import { useAgentsQuery } from '~/queries/useAgents'
import { useStartRunMutation } from '~/queries/useRuns'

const props = defineProps<{
  agentId?: string | null
}>()

const emit = defineEmits<{ close: [] }>()

const open = defineModel<boolean>('open', { default: false })

const toast = useToast()

const selectedAgentId = ref(props.agentId ?? '')
const task = ref('')

// Fetch agents for dropdown
const { data: agentsData } = useAgentsQuery()
const agentOptions = computed(() => {
  const agents = agentsData.value?.pages.flatMap(p => p.data) ?? []
  return agents.map(a => ({ label: a.name, value: a.id }))
})

// Mutation — uses computed agentId
const startRun = useStartRunMutation(computed(() => selectedAgentId.value))

const canSubmit = computed(() => selectedAgentId.value && task.value.trim().length > 0)

// Reset form when opening
watch(open, (val) => {
  if (val) {
    if (props.agentId) selectedAgentId.value = props.agentId
    task.value = ''
  }
})

watch(() => props.agentId, (val) => {
  if (val) selectedAgentId.value = val
})

function close() {
  open.value = false
}

async function onSubmit() {
  if (!canSubmit.value) return
  try {
    const res = await startRun.mutateAsync(task.value.trim())
    close()
    await navigateTo(`/runs/${res.data.id}`)
  } catch (err: unknown) {
    const msg = getErrorMessage(err, 'Failed to start run.')
    toast.add({ title: 'Error', description: msg, color: 'error' })
  }
}
</script>

<template>
  <UModal
    :open="open"
    @close="close"
    @after:leave="emit('close')"
  >
    <template #content>
      <UCard>
        <template #header>
          <div class="flex items-center gap-2">
            <div class="flex items-center justify-center w-8 h-8 rounded-lg bg-primary-50 dark:bg-primary-950">
              <UIcon
                name="i-lucide-play"
                class="w-4 h-4 text-primary"
              />
            </div>
            <h3 class="text-base font-semibold">
              New Run
            </h3>
          </div>
        </template>

        <div class="space-y-4">
          <!-- Agent select -->
          <div class="space-y-1.5">
            <label class="text-sm font-medium">Agent</label>
            <USelectMenu
              v-model="selectedAgentId"
              :items="agentOptions"
              placeholder="Select an agent..."
              value-key="value"
              class="w-full"
            />
          </div>

          <!-- Task input -->
          <div class="space-y-1.5">
            <label class="text-sm font-medium">Task</label>
            <UTextarea
              v-model="task"
              placeholder="Describe the task you want this agent to perform..."
              :rows="4"
              class="w-full"
              autofocus
            />
            <p class="text-xs text-muted">
              Max 10,000 characters
            </p>
          </div>
        </div>

        <template #footer>
          <div class="flex justify-end gap-3">
            <UButton
              color="neutral"
              variant="outline"
              @click="close"
            >
              Cancel
            </UButton>
            <UButton
              icon="i-lucide-play"
              :loading="startRun.isPending.value"
              :disabled="!canSubmit"
              @click="onSubmit"
            >
              Run Agent
            </UButton>
          </div>
        </template>
      </UCard>
    </template>
  </UModal>
</template>
