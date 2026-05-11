<script setup lang="ts">
import { runSchema, type RunForm } from '~/validations/run'
import { useStartRunMutation } from '~/queries/useRuns'
import { useUserTier } from '~/composables/useUserTier'

const props = defineProps<{
  agentId?: string | null
}>()

const emit = defineEmits<{ close: [] }>()

const open = defineModel<boolean>('open', { default: false })

const toast = useToast()
const { tier: userTier } = useUserTier()

const form = reactive<RunForm>({
  agent_id: props.agentId ?? '',
  task: ''
})
const files = ref<File[]>([])
const debugMode = ref(false)

const startRun = useStartRunMutation(computed(() => form.agent_id))

watch(open, (val) => {
  if (val) {
    if (props.agentId) form.agent_id = props.agentId
    form.task = ''
    files.value = []
    debugMode.value = false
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
    const code = getErrorCode(err)
    const msg = getErrorMessage(err, 'Failed to start run.')
    const title = code === 'IMAGE_LIMIT_EXCEEDED' || code === 'IMAGE_SIZE_EXCEEDED'
      ? 'Image limit'
      : 'Error'
    toast.add({ title, description: msg, color: 'error' })
  }
}
</script>

<template>
  <UModal
    v-model:open="open"
    title="New Run"
    :dismissible="!startRun.isPending.value"
    :ui="{ footer: 'justify-between' }"
    @after:leave="emit('close')"
  >
    <template #body>
      <UForm
        id="run-form"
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
          :tier="userTier"
        />
      </UForm>
    </template>

    <template #footer>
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
          form="run-form"
          icon="i-lucide-play"
          :loading="startRun.isPending.value"
        >
          Run Agent
        </UButton>
      </div>
    </template>
  </UModal>
</template>
