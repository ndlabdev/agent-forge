<script setup lang="ts">
import {
  UPLOAD_MAX_FILES,
  UPLOAD_MAX_FILE_SIZE_MB,
  UPLOAD_ALLOWED_TYPES,
  UPLOAD_IMAGE_TYPES,
  UPLOAD_AUDIO_TYPES,
  getImageLimits,
  getAudioLimits,
  type UserTier
} from '~/utils/constants'
import { formatFileSize } from '~/utils/formatters'

const props = defineProps<{
  tier?: UserTier
}>()

const files = defineModel<File[]>('files', { default: () => [] })

const toast = useToast()
const fileInputRef = ref<HTMLInputElement>()
const isDragging = ref(false)

// Scrollable file-list cap: ~3 rows visible, scroll for more
const FILE_LIST_MAX_HEIGHT_PX = 176

const imageLimits = computed(() => getImageLimits(props.tier))
const currentImageCount = computed(
  () => files.value.filter(f => UPLOAD_IMAGE_TYPES.includes(f.type)).length
)
const imageQuotaReached = computed(
  () => currentImageCount.value >= imageLimits.value.maxImages
)

const audioLimits = computed(() => getAudioLimits(props.tier))
const currentAudioCount = computed(
  () => files.value.filter(f => UPLOAD_AUDIO_TYPES.includes(f.type)).length
)

// Preview lifecycle — single source of truth via watchEffect + onCleanup.
// WeakMap pairs each File instance with its blob URL; revoking happens
// when files change or component unmounts, never leaking.
const previews = shallowRef(new Map<File, string>())

function fileKey(f: File): string {
  return `${f.name}__${f.size}__${f.lastModified}`
}

watchEffect((onCleanup) => {
  const next = new Map<File, string>()
  for (const f of files.value) {
    if (!f.type.startsWith('image/')) continue
    const existing = previews.value.get(f)
    next.set(f, existing ?? URL.createObjectURL(f))
  }
  // Revoke URLs for files no longer in list
  for (const [f, url] of previews.value) {
    if (!next.has(f)) URL.revokeObjectURL(url)
  }
  previews.value = next

  onCleanup(() => {
    for (const url of next.values()) URL.revokeObjectURL(url)
  })
})

function previewFor(f: File): string | undefined {
  return previews.value.get(f)
}

function validateAndAddFiles(newFiles: FileList | File[]) {
  const { maxImages, maxImageSizeMb } = imageLimits.value
  const { maxAudio, maxAudioSizeMb } = audioLimits.value
  let imageCount = currentImageCount.value
  let audioCount = currentAudioCount.value
  const imageMaxBytes = maxImageSizeMb * 1024 * 1024
  const audioMaxBytes = maxAudioSizeMb * 1024 * 1024
  const docMaxBytes = UPLOAD_MAX_FILE_SIZE_MB * 1024 * 1024
  const tier = props.tier ?? 'free'

  for (const file of newFiles) {
    if (files.value.length >= UPLOAD_MAX_FILES) {
      toast.add({ title: 'File limit', description: `Maximum ${UPLOAD_MAX_FILES} files per run`, color: 'warning' })
      break
    }

    if (!UPLOAD_ALLOWED_TYPES.includes(file.type)) {
      toast.add({ title: 'Unsupported type', description: `${file.name} — type not allowed`, color: 'error' })
      continue
    }

    const isImage = UPLOAD_IMAGE_TYPES.includes(file.type)
    const isAudio = UPLOAD_AUDIO_TYPES.includes(file.type)

    if (isImage) {
      if (imageCount >= maxImages) {
        toast.add({
          title: 'Image limit reached',
          description: `Your ${tier} plan allows ${maxImages} image(s) per run.${tier === 'free' ? ' Upgrade to Pro for more.' : ''}`,
          color: 'warning'
        })
        continue
      }
      if (file.size > imageMaxBytes) {
        toast.add({
          title: 'Image too large',
          description: `${file.name} exceeds the ${maxImageSizeMb}MB limit for your plan.`,
          color: 'error'
        })
        continue
      }
    } else if (isAudio) {
      if (maxAudio === 0) {
        toast.add({
          title: 'Audio not available',
          description: `Audio is not available on the ${tier} plan. Upgrade to Pro to send audio.`,
          color: 'warning'
        })
        continue
      }
      if (audioCount >= maxAudio) {
        toast.add({
          title: 'Audio limit reached',
          description: `Your ${tier} plan allows ${maxAudio} audio file(s) per run.`,
          color: 'warning'
        })
        continue
      }
      if (file.size > audioMaxBytes) {
        toast.add({
          title: 'Audio too large',
          description: `${file.name} exceeds the ${maxAudioSizeMb}MB limit for your plan.`,
          color: 'error'
        })
        continue
      }
    } else if (file.size > docMaxBytes) {
      toast.add({ title: 'File too large', description: `${file.name} exceeds ${UPLOAD_MAX_FILE_SIZE_MB}MB limit`, color: 'error' })
      continue
    }

    // Dedup by (name, size, lastModified) — same content fingerprint
    const key = fileKey(file)
    if (files.value.some(f => fileKey(f) === key)) continue

    files.value.push(file)
    if (isImage) imageCount += 1
    else if (isAudio) audioCount += 1
  }
}

function onFileSelect(e: Event) {
  const input = e.target as HTMLInputElement
  if (input.files) {
    validateAndAddFiles(input.files)
    input.value = ''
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

function onDropzoneKey(e: KeyboardEvent) {
  if (e.key === 'Enter' || e.key === ' ') {
    e.preventDefault()
    fileInputRef.value?.click()
  }
}

const docCount = computed(
  () => files.value.length - currentImageCount.value - currentAudioCount.value
)
</script>

<template>
  <div class="space-y-2">
    <div
      class="rounded-lg border-2 border-dashed transition-colors cursor-pointer focus:outline-none focus-visible:ring-2 focus-visible:ring-primary"
      :class="isDragging
        ? 'border-primary bg-primary/5'
        : 'border-gray-200 dark:border-gray-700 hover:border-gray-300 dark:hover:border-gray-600'"
      role="button"
      tabindex="0"
      aria-label="Upload files: drag and drop or press Enter to browse"
      @dragover="onDragOver"
      @dragleave="onDragLeave"
      @drop="onDrop"
      @click="fileInputRef?.click()"
      @keydown="onDropzoneKey"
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
          PDF, TXT, CSV, Markdown — up to {{ UPLOAD_MAX_FILE_SIZE_MB }}MB
        </p>
        <p class="text-xs text-gray-400 dark:text-gray-500">
          Images: {{ imageLimits.maxImages }} × up to {{ imageLimits.maxImageSizeMb }}MB
        </p>
        <p
          v-if="audioLimits.maxAudio > 0"
          class="text-xs text-gray-400 dark:text-gray-500"
        >
          Audio (transcribed): {{ audioLimits.maxAudio }} × up to {{ audioLimits.maxAudioSizeMb }}MB
        </p>
      </div>

      <div
        v-else
        class="p-3 space-y-2"
        @click.stop
      >
        <div
          class="space-y-2 overflow-y-auto pr-1 -mr-1"
          :style="{ maxHeight: `${FILE_LIST_MAX_HEIGHT_PX}px` }"
        >
          <div
            v-for="(file, index) in files"
            :key="fileKey(file)"
            class="flex items-center gap-2 rounded-md bg-gray-50 dark:bg-gray-800 px-3 py-2 min-w-0"
          >
            <img
              v-if="file.type.startsWith('image/') && previewFor(file)"
              :src="previewFor(file)"
              :alt="`Preview of ${file.name}`"
              class="w-9 h-9 rounded-md object-cover shrink-0 border border-gray-200 dark:border-gray-700"
            >
            <UIcon
              v-else
              :name="file.type.startsWith('audio/')
                ? 'i-lucide-file-audio'
                : file.type === 'application/pdf' ? 'i-lucide-file-text' : 'i-lucide-file'"
              class="w-4 h-4 text-gray-500 shrink-0"
              aria-hidden="true"
            />
            <span
              class="text-sm truncate flex-1 min-w-0"
              :title="file.name"
            >{{ file.name }}</span>
            <span class="text-xs text-gray-400 shrink-0">{{ formatFileSize(file.size) }}</span>
            <UButton
              icon="i-lucide-x"
              size="xs"
              variant="ghost"
              color="neutral"
              :aria-label="`Remove ${file.name}`"
              @click="removeFile(index)"
            />
          </div>
        </div>

        <div class="flex items-center justify-between pt-1 text-[11px] text-gray-400 tabular-nums">
          <button
            v-if="files.length < UPLOAD_MAX_FILES"
            class="flex items-center gap-1 text-xs text-gray-500 hover:text-gray-700 dark:hover:text-gray-300 transition-colors"
            @click="fileInputRef?.click()"
          >
            <UIcon
              name="i-lucide-plus"
              class="w-3 h-3"
              aria-hidden="true"
            />
            Add more files
          </button>
          <span class="ml-auto">
            <span v-if="docCount > 0">{{ docCount }} {{ docCount === 1 ? 'doc' : 'docs' }}</span>
            <span
              v-if="docCount > 0 && currentImageCount > 0"
              class="mx-1"
            >·</span>
            <span v-if="currentImageCount > 0 || imageLimits.maxImages > 0">
              {{ currentImageCount }}/{{ imageLimits.maxImages }} images
            </span>
            <span
              v-if="currentAudioCount > 0"
              class="mx-1"
            >·</span>
            <span v-if="currentAudioCount > 0">
              {{ currentAudioCount }}/{{ audioLimits.maxAudio }} audio
            </span>
          </span>
        </div>
      </div>
    </div>

    <p
      v-if="imageQuotaReached && (props.tier ?? 'free') === 'free'"
      class="text-xs text-amber-600 dark:text-amber-400 flex items-center gap-1"
    >
      <UIcon
        name="i-lucide-info"
        class="w-3.5 h-3.5"
        aria-hidden="true"
      />
      Free plan: 1 image per run.
      <NuxtLink
        to="/billing"
        class="underline hover:no-underline"
      >
        Upgrade to Pro
      </NuxtLink>
      for {{ getImageLimits('pro').maxImages }} images.
    </p>
    <p
      v-else-if="imageQuotaReached"
      class="text-xs text-gray-500 dark:text-gray-400 flex items-center gap-1"
    >
      <UIcon
        name="i-lucide-info"
        class="w-3.5 h-3.5"
        aria-hidden="true"
      />
      Image limit reached for your plan ({{ imageLimits.maxImages }}).
    </p>
  </div>
</template>
