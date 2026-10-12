<script setup lang="ts">
defineProps<{
  uploading?: boolean
}>()

const emit = defineEmits<{
  upload: [file: File]
}>()

const dragOver = ref(false)
const fileInput = ref<HTMLInputElement | null>(null)

const ALLOWED_TYPES = [
  'application/pdf', 'text/plain', 'text/csv', 'text/markdown', 'text/html',
  'application/vnd.openxmlformats-officedocument.wordprocessingml.document'
]
const ALLOWED_EXTENSIONS = ['.pdf', '.txt', '.csv', '.md', '.docx', '.html', '.htm']
const MAX_SIZE_MB = 10

function validateAndUpload(file: File) {
  if (!ALLOWED_TYPES.includes(file.type) && !ALLOWED_EXTENSIONS.some(ext => file.name.toLowerCase().endsWith(ext))) {
    const toast = useToast()
    toast.add({ title: 'Invalid file type', description: `Allowed: ${ALLOWED_EXTENSIONS.join(', ')}`, color: 'error' })
    return
  }
  if (file.size > MAX_SIZE_MB * 1024 * 1024) {
    const toast = useToast()
    toast.add({ title: 'File too large', description: `Max size: ${MAX_SIZE_MB}MB`, color: 'error' })
    return
  }
  emit('upload', file)
}

function onDrop(e: DragEvent) {
  dragOver.value = false
  const file = e.dataTransfer?.files?.[0]
  if (file) {
    validateAndUpload(file)
  }
}

function onFileSelect(e: Event) {
  const input = e.target as HTMLInputElement
  const file = input.files?.[0]
  if (file) {
    validateAndUpload(file)
    input.value = ''
  }
}
</script>

<template>
  <div
    class="relative border-2 border-dashed rounded-xl p-6 sm:p-8 text-center transition-colors cursor-pointer"
    :class="dragOver
      ? 'border-primary bg-primary-50/50 dark:bg-primary-950/30'
      : 'border-gray-200 dark:border-gray-800 hover:border-gray-300 dark:hover:border-gray-700'"
    @dragenter.prevent="dragOver = true"
    @dragover.prevent="dragOver = true"
    @dragleave.prevent="dragOver = false"
    @drop.prevent="onDrop"
    @click="fileInput?.click()"
  >
    <input
      ref="fileInput"
      type="file"
      class="hidden"
      :accept="ALLOWED_EXTENSIONS.join(',')"
      @change="onFileSelect"
    >

    <div
      v-if="uploading"
      class="flex flex-col items-center gap-2"
    >
      <UIcon
        name="i-lucide-loader-2"
        class="w-8 h-8 text-primary animate-spin"
      />
      <p class="text-sm font-medium">
        Uploading...
      </p>
    </div>

    <div
      v-else
      class="flex flex-col items-center gap-2"
    >
      <UIcon
        name="i-lucide-upload-cloud"
        class="w-8 h-8 text-muted"
      />
      <p class="text-sm font-medium">
        Drop a file here or click to browse
      </p>
      <p class="text-xs text-muted">
        PDF, DOCX, HTML, TXT, CSV, MD — up to {{ MAX_SIZE_MB }}MB
      </p>
    </div>
  </div>
</template>
