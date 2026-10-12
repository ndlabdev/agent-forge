<script setup lang="ts">
import type { AgentExport } from '~/types/agent'

const props = defineProps<{
  open: boolean
  loading: boolean
}>()

const emit = defineEmits<{
  close: []
  submit: [data: AgentExport]
}>()

const fileError = ref('')
const parsedData = ref<AgentExport | null>(null)
const fileName = ref('')

const MAX_FILE_SIZE = 1_000_000 // 1 MB — generous for a JSON config

function handleFileSelect(event: Event) {
  const input = event.target as HTMLInputElement
  const file = input.files?.[0]
  if (!file) return

  fileError.value = ''
  parsedData.value = null
  fileName.value = file.name

  if (!file.name.endsWith('.json')) {
    fileError.value = 'Please select a .json file'
    return
  }

  if (file.size > MAX_FILE_SIZE) {
    fileError.value = 'File is too large (max 1 MB)'
    return
  }

  const reader = new FileReader()
  reader.onload = (e) => {
    try {
      const json = JSON.parse(e.target?.result as string)

      // Basic structural check — full validation happens on the backend
      // An agent with steps comes with the agents its steps run.
      if (Array.isArray(json.pipeline) && json.pipeline.length) {
        if (!json.name || !json.step_agents || typeof json.step_agents !== 'object') {
          fileError.value = 'Invalid agent file: an agent with steps needs a name and its step agents'
          return
        }
        parsedData.value = {
          export_version: json.export_version ?? 1,
          name: json.name,
          description: json.description ?? null,
          system_prompt: '',
          model_preference: 'auto',
          tools: [],
          max_steps: 10,
          max_budget: 0.50,
          is_public: false,
          pipeline: json.pipeline,
          step_agents: json.step_agents
        }
        return
      }

      if (!json.name || !json.system_prompt || !json.model_preference) {
        fileError.value = 'Invalid agent file: missing required fields (name, system_prompt, model_preference)'
        return
      }

      parsedData.value = {
        export_version: json.export_version ?? 1,
        name: json.name,
        description: json.description ?? null,
        system_prompt: json.system_prompt,
        model_preference: json.model_preference,
        tools: json.tools ?? [],
        max_steps: json.max_steps ?? 10,
        max_budget: json.max_budget ?? 0.50,
        is_public: json.is_public ?? false
      }
    } catch {
      fileError.value = 'Invalid JSON file'
    }
  }
  reader.readAsText(file)
}

function handleSubmit() {
  if (parsedData.value) {
    emit('submit', parsedData.value)
  }
}

function reset() {
  fileError.value = ''
  parsedData.value = null
  fileName.value = ''
}

watch(() => props.open, (open) => {
  if (!open) reset()
})
</script>

<template>
  <UModal
    :open="open"
    @close="emit('close')"
  >
    <template #header>
      <h3 class="text-base font-semibold">
        Import Agent
      </h3>
    </template>

    <template #body>
      <div class="space-y-4">
        <p class="text-sm text-muted">
          Upload a previously exported agent JSON file to create a new agent with the same configuration.
        </p>

        <div>
          <label
            class="flex flex-col items-center justify-center gap-2 rounded-xl border-2 border-dashed border-default p-8 cursor-pointer hover:border-primary transition-colors"
          >
            <UIcon
              name="i-lucide-upload"
              class="size-8 text-muted"
            />
            <span class="text-sm font-medium">
              {{ fileName || 'Choose a .json file' }}
            </span>
            <span class="text-xs text-muted">
              Click to browse
            </span>
            <input
              type="file"
              accept=".json"
              class="hidden"
              @change="handleFileSelect"
            >
          </label>

          <p
            v-if="fileError"
            class="text-xs text-error mt-2"
          >
            {{ fileError }}
          </p>
        </div>

        <!-- Preview -->
        <div
          v-if="parsedData"
          class="rounded-xl border border-default bg-default p-4 space-y-2"
        >
          <h4 class="text-sm font-semibold">
            Preview
          </h4>
          <div class="grid grid-cols-2 gap-2 text-xs">
            <div>
              <span class="text-muted">Name:</span>
              <span class="ml-1 font-medium">{{ parsedData.name }}</span>
            </div>
            <div>
              <span class="text-muted">Model:</span>
              <span class="ml-1 font-medium">{{ parsedData.model_preference }}</span>
            </div>
            <div>
              <span class="text-muted">Max Steps:</span>
              <span class="ml-1 font-medium">{{ parsedData.max_steps }}</span>
            </div>
            <div>
              <span class="text-muted">Max Budget:</span>
              <span class="ml-1 font-medium">${{ parsedData.max_budget }}</span>
            </div>
          </div>
          <div
            v-if="parsedData.tools.length"
            class="flex flex-wrap gap-1 pt-1"
          >
            <UBadge
              v-for="tool in parsedData.tools"
              :key="tool"
              color="neutral"
              variant="subtle"
              size="xs"
            >
              {{ tool }}
            </UBadge>
          </div>
          <p
            v-if="parsedData.description"
            class="text-xs text-muted pt-1 line-clamp-2"
          >
            {{ parsedData.description }}
          </p>
        </div>
      </div>
    </template>

    <template #footer>
      <div class="flex justify-end gap-2">
        <UButton
          color="neutral"
          variant="outline"
          @click="emit('close')"
        >
          Cancel
        </UButton>
        <UButton
          :disabled="!parsedData"
          :loading="loading"
          @click="handleSubmit"
        >
          Import Agent
        </UButton>
      </div>
    </template>
  </UModal>
</template>
