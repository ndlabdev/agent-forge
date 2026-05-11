<script setup lang="ts">
import { runSchema, type RunForm } from '~/validations/run'
import { useStartRunMutation } from '~/queries/useRuns'

const props = defineProps<{
  agentId?: string | null
}>()

const emit = defineEmits<{ close: [] }>()

const open = defineModel<boolean>('open', { default: false })

const toast = useToast()

const form = reactive<RunForm>({
  agent_id: props.agentId ?? '',
  task: ''
})
const files = ref<File[]>([])
const debugMode = ref(false)

// Mutation — uses computed agentId
const startRun = useStartRunMutation(computed(() => form.agent_id))

// Reset form when opening
watch(open, (val) => {
  if (val) {
    if (props.agentId) form.agent_id = props.agentId
    form.task = ''
    files.value = []
  }
})

watch(() => props.agentId, (val) => {
  if (val) form.agent_id = val
})

function close() {
  open.value = false
}

async function onSubmit() {
  try {
    const res = await startRun.mutateAsync({
      task: form.task.trim(),
      files: files.value.length > 0 ? files.value : undefined,
      debug: debugMode.value
    })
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

        <UForm
          :schema="runSchema"
          :state="form"
          class="space-y-4"
          @submit="onSubmit"
        >
          <UFormField
            label="Agent"
            name="agent_id"
            required
          >
            <AgentSelectMenu
              v-model="form.agent_id"
              placeholder="Select an agent..."
              class="w-full"
            />
          </UFormField>

          <UFormField
            label="Task"
            name="task"
            required
          >
            <UTextarea
              v-model="form.task"
              placeholder="Describe the task you want this agent to perform..."
              :rows="4"
              class="w-full"
              autofocus
            />
            <template #hint>
              Max 10,000 characters
            </template>
          </UFormField>

          <CommonFileDropZone
            v-model:files="files"
          />

          <div class="flex items-center justify-between pt-2">
            <label class="flex items-center gap-2 cursor-pointer">
              <USwitch
                v-model="debugMode"
                size="xs"
              />
              <span class="text-xs text-muted flex items-center gap-1">
                <UIcon
                  name="i-lucide-bug"
                  class="size-3"
                />
                Debug
              </span>
            </label>
            <div class="flex gap-3">
              <UButton
                color="neutral"
                variant="outline"
                @click="close"
              >
                Cancel
              </UButton>
              <UButton
                type="submit"
                icon="i-lucide-play"
                :loading="startRun.isPending.value"
              >
                Run Agent
              </UButton>
            </div>
          </div>
        </UForm>
      </UCard>
    </template>
  </UModal>
</template>
