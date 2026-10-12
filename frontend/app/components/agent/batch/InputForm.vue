<script setup lang="ts">
import { batchRunSchema, type BatchRunForm } from '~/validations/batch-run'
import { BATCH_DEFAULT_CONCURRENCY, BATCH_MAX_CONCURRENCY } from '~/utils/constants'
import { useUserQuery } from '~/queries/useUser'

defineProps<{
  loading: boolean
}>()

const emit = defineEmits<{
  submit: [tasks: string[], concurrency: number]
}>()

const form = reactive<BatchRunForm>({
  tasks: '',
  concurrency: BATCH_DEFAULT_CONCURRENCY
})

// How many tasks a batch runs at once is capped by the plan (the server decides; this mirrors it).
const { data: userData } = useUserQuery()
const maxConcurrency = computed(() => BATCH_MAX_CONCURRENCY[userData.value?.data?.tier ?? ''] ?? BATCH_DEFAULT_CONCURRENCY)

const fileInput = ref<HTMLInputElement>()
const csvFileName = ref('')

const debouncedTasks = refDebounced(toRef(form, 'tasks'), 300)

const parsedTasks = computed(() =>
  debouncedTasks.value.split('\n').map(l => l.trim()).filter(Boolean)
)
const taskCount = computed(() => parsedTasks.value.length)
const taskError = computed(() => {
  if (taskCount.value > 500) return `Maximum 500 tasks allowed (currently ${taskCount.value})`
  return ''
})

const MAX_FILE_SIZE = 2 * 1024 * 1024 // 2MB
const fileError = ref('')

function handleFileUpload(event: Event) {
  const file = (event.target as HTMLInputElement).files?.[0]
  if (!file) return
  fileError.value = ''

  if (file.size > MAX_FILE_SIZE) {
    fileError.value = `File too large (${(file.size / 1024 / 1024).toFixed(1)}MB). Maximum 2MB.`
    return
  }

  csvFileName.value = file.name

  const reader = new FileReader()
  reader.onload = (e) => {
    const content = e.target?.result as string
    let lines: string[]

    if (file.name.endsWith('.json')) {
      try {
        const parsed = JSON.parse(content)
        lines = Array.isArray(parsed)
          ? parsed.map((item: unknown) => typeof item === 'string' ? item : JSON.stringify(item))
          : [content]
      } catch {
        lines = content.split('\n')
      }
    } else {
      lines = content.split('\n')
    }

    const tasks = lines.map(l => l.trim()).filter(Boolean)

    if (tasks.length > 500) {
      fileError.value = `File has ${tasks.length} tasks. Maximum 500 allowed.`
      csvFileName.value = ''
      return
    }

    form.tasks = tasks.join('\n')
    fileError.value = ''
  }
  reader.readAsText(file)
}

function onSubmit() {
  const tasks = parsedTasks.value
  if (!tasks.length || tasks.length > 500) return
  emit('submit', tasks, form.concurrency)
}

function clear() {
  form.tasks = ''
  csvFileName.value = ''
}
</script>

<template>
  <div class="rounded-xl border border-default bg-default p-5 sm:p-6 space-y-4">
    <div class="flex items-center gap-3">
      <div class="flex items-center justify-center size-10 rounded-xl bg-amber-100 dark:bg-amber-900/30">
        <UIcon
          name="i-lucide-layers"
          class="size-5 text-amber-600 dark:text-amber-400"
        />
      </div>
      <div>
        <p class="text-sm font-semibold">
          Batch Input
        </p>
        <p class="text-xs text-muted mt-0.5">
          Enter one task per line (max 500), or upload a CSV/TXT/JSON file.
        </p>
      </div>
    </div>

    <UForm
      :schema="batchRunSchema"
      :state="form"
      @submit="onSubmit"
    >
      <!-- File upload -->
      <p
        v-if="fileError"
        class="text-xs text-error mb-2"
      >
        {{ fileError }}
      </p>
      <div class="flex items-center gap-2 mb-3">
        <UButton
          size="xs"
          icon="i-lucide-upload"
          label="Upload File"
          variant="outline"
          color="neutral"
          @click="fileInput?.click()"
        />
        <template v-if="csvFileName">
          <span class="text-xs text-muted flex items-center gap-1">
            <UIcon
              name="i-lucide-file-text"
              class="size-3.5"
            />
            {{ csvFileName }}
          </span>
          <UButton
            icon="i-lucide-x"
            size="xs"
            variant="ghost"
            color="neutral"
            @click="clear"
          />
        </template>
        <input
          ref="fileInput"
          type="file"
          accept=".csv,.txt,.tsv,.json"
          class="hidden"
          @change="handleFileUpload"
        >
      </div>

      <UFormField
        name="tasks"
        :error="taskError"
      >
        <UTextarea
          v-model="form.tasks"
          placeholder="Summarize this article about AI safety&#10;Write a product description for wireless headphones&#10;Translate this paragraph to Spanish"
          :rows="8"
          class="w-full font-mono text-xs"
        />
      </UFormField>

      <div class="flex items-center justify-between gap-4 mt-3">
        <UFormField
          label="Tasks at once"
          name="concurrency"
          :help="`Up to ${maxConcurrency} on your plan`"
        >
          <UInput
            v-model.number="form.concurrency"
            type="number"
            :min="1"
            :max="maxConcurrency"
            class="w-20"
          />
        </UFormField>

        <p class="text-xs text-muted">
          {{ taskCount }} task{{ taskCount !== 1 ? 's' : '' }}
        </p>
      </div>

      <div class="flex items-center gap-2 mt-3">
        <UButton
          type="submit"
          label="Start Batch"
          icon="i-lucide-play"
          size="sm"
          :loading="loading"
          :disabled="!taskCount || taskCount > 500"
        />
        <UButton
          v-if="form.tasks"
          label="Clear"
          variant="ghost"
          color="neutral"
          size="sm"
          @click="clear"
        />
      </div>
    </UForm>
  </div>
</template>
