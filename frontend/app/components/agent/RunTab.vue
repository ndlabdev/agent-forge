<script setup lang="ts">
import { useStartRunMutation } from '~/queries/useRuns'
import { useCreditsQuery } from '~/queries/useCredits'
import { UPLOAD_MAX_FILES, UPLOAD_MAX_FILE_SIZE_MB, UPLOAD_ALLOWED_TYPES } from '~/utils/constants'
import { formatFileSize } from '~/utils/formatters'

const props = defineProps<{
  agentId: string
}>()

const toast = useToast()
const startRun = useStartRunMutation(props.agentId)
const { data: credits } = useCreditsQuery()
const task = ref('')
const files = ref<File[]>([])
const fileInputRef = ref<HTMLInputElement>()
const isDragging = ref(false)

const hasCredits = computed(() => credits.value > 0)
const canRun = computed(() => task.value.trim().length > 0 && hasCredits.value)

function validateAndAddFiles(newFiles: FileList | File[]) {
  for (const file of newFiles) {
    if (files.value.length >= UPLOAD_MAX_FILES) {
      toast.add({ title: 'File limit', description: `Maximum ${UPLOAD_MAX_FILES} files per run`, color: 'warning' })
      break
    }

    if (file.size > UPLOAD_MAX_FILE_SIZE_MB * 1024 * 1024) {
      toast.add({ title: 'File too large', description: `${file.name} exceeds ${UPLOAD_MAX_FILE_SIZE_MB}MB limit`, color: 'error' })
      continue
    }

    if (!UPLOAD_ALLOWED_TYPES.includes(file.type)) {
      toast.add({ title: 'Unsupported type', description: `${file.name} — type not allowed`, color: 'error' })
      continue
    }

    // Avoid duplicates
    if (files.value.some(f => f.name === file.name && f.size === file.size)) continue

    files.value.push(file)
  }
}

function onFileSelect(e: Event) {
  const input = e.target as HTMLInputElement
  if (input.files) {
    validateAndAddFiles(input.files)
    input.value = '' // reset to allow re-selecting same file
  }
}

function removeFile(index: number) {
  files.value.splice(index, 1)
}

function onDragOver(e: DragEvent) {
  e.preventDefault()
  isDragging.value = true
}

function onDragLeave() {
  isDragging.value = false
}

function onDrop(e: DragEvent) {
  e.preventDefault()
  isDragging.value = false
  if (e.dataTransfer?.files) {
    validateAndAddFiles(e.dataTransfer.files)
  }
}

async function onRun() {
  if (!canRun.value) return
  try {
    const res = await startRun.mutateAsync({
      task: task.value.trim(),
      files: files.value.length > 0 ? files.value : undefined,
    })
    task.value = ''
    files.value = []
    await navigateTo(`/runs/${res.data.id}`)
  } catch (err: unknown) {
    const msg = getErrorMessage(err, 'Failed to start run.')
    toast.add({ title: 'Error', description: msg, color: 'error' })
  }
}

function onKeydown(e: KeyboardEvent) {
  if ((e.metaKey || e.ctrlKey) && e.key === 'Enter') {
    e.preventDefault()
    onRun()
  }
}
</script>

<template>
  <div
    v-if="!hasCredits"
    class="flex items-center gap-2 rounded-lg bg-amber-50 dark:bg-amber-950/30 border border-amber-200 dark:border-amber-800 px-4 py-3 mb-4"
  >
    <UIcon
      name="i-lucide-circle-alert"
      class="w-4 h-4 text-amber-600 dark:text-amber-400 shrink-0"
    />
    <p class="text-sm text-amber-700 dark:text-amber-300">
      You have no credits remaining.
      <NuxtLink
        to="/settings/billing"
        class="font-medium underline underline-offset-2"
      >
        Add credits
      </NuxtLink>
      to run this agent.
    </p>
  </div>

  <UTextarea
    v-model="task"
    placeholder="Research the latest trends in AI agents and summarize them..."
    :rows="5"
    class="w-full"
    @keydown="onKeydown"
  />

  <!-- File upload area -->
  <div
    class="mt-3 rounded-lg border-2 border-dashed transition-colors cursor-pointer"
    :class="isDragging
      ? 'border-primary bg-primary/5'
      : 'border-gray-200 dark:border-gray-700 hover:border-gray-300 dark:hover:border-gray-600'"
    @dragover="onDragOver"
    @dragleave="onDragLeave"
    @drop="onDrop"
    @click="fileInputRef?.click()"
  >
    <input
      ref="fileInputRef"
      type="file"
      multiple
      :accept="UPLOAD_ALLOWED_TYPES.join(',')"
      class="hidden"
      @change="onFileSelect"
    >

    <div
      v-if="files.length === 0"
      class="flex flex-col items-center gap-1.5 py-4 text-center"
    >
      <UIcon
        name="i-lucide-paperclip"
        class="w-5 h-5 text-gray-400"
      />
      <p class="text-sm text-gray-500 dark:text-gray-400">
        Drag & drop files or click to browse
      </p>
      <p class="text-xs text-gray-400 dark:text-gray-500">
        PDF, TXT, CSV, Markdown, PNG, JPG, WebP — max {{ UPLOAD_MAX_FILE_SIZE_MB }}MB each, {{ UPLOAD_MAX_FILES }} files
      </p>
    </div>

    <div
      v-else
      class="p-3 space-y-2"
      @click.stop
    >
      <div
        v-for="(file, index) in files"
        :key="`${file.name}-${file.size}`"
        class="flex items-center gap-2 rounded-md bg-gray-50 dark:bg-gray-800 px-3 py-2"
      >
        <UIcon
          :name="file.type === 'application/pdf' ? 'i-lucide-file-text' : file.type.startsWith('image/') ? 'i-lucide-image' : 'i-lucide-file'"
          class="w-4 h-4 text-gray-500 shrink-0"
        />
        <span class="text-sm truncate flex-1">{{ file.name }}</span>
        <span class="text-xs text-gray-400 shrink-0">{{ formatFileSize(file.size) }}</span>
        <UButton
          icon="i-lucide-x"
          size="xs"
          variant="ghost"
          color="neutral"
          @click="removeFile(index)"
        />
      </div>

      <button
        v-if="files.length < UPLOAD_MAX_FILES"
        class="flex items-center gap-1 text-xs text-gray-500 hover:text-gray-700 dark:hover:text-gray-300 transition-colors"
        @click="fileInputRef?.click()"
      >
        <UIcon
          name="i-lucide-plus"
          class="w-3 h-3"
        />
        Add more files
      </button>
    </div>
  </div>

  <div class="flex items-center justify-between mt-4">
    <UButton
      icon="i-lucide-play"
      :loading="startRun.isPending.value"
      :disabled="!canRun"
      @click="onRun"
    >
      Run Agent
    </UButton>
    <kbd class="hidden sm:inline text-xs text-muted">
      ⌘ Enter
    </kbd>
  </div>
</template>
