<script setup lang="ts">
import type { RunAttachment } from '~/types/run'

const props = withDefaults(defineProps<{
  runId: string
  attachment: RunAttachment
  /** Tailwind classes for the thumbnail box. */
  thumbClass?: string
}>(), { thumbClass: 'w-full aspect-square' })

const toast = useToast()
const { objectUrl, download } = useRunFiles()
const src = ref<string | null>(null)
const failed = ref<string | null>(null)
const open = ref(false)

onMounted(async () => {
  try {
    src.value = await objectUrl(props.runId, props.attachment)
  } catch (err: unknown) {
    failed.value = err instanceof Error ? err.message : 'Could not load image'
  }
})

async function onDownload() {
  try {
    await download(props.runId, props.attachment)
  } catch (err: unknown) {
    toast.add({ title: 'Download failed', description: err instanceof Error ? err.message : undefined, color: 'error' })
  }
}
</script>

<template>
  <div>
    <button
      type="button"
      class="group relative block overflow-hidden rounded-lg border border-default bg-elevated"
      :class="thumbClass"
      :disabled="!src"
      :aria-label="`Open ${attachment.filename}`"
      @click="open = true"
    >
      <img
        v-if="src"
        :src="src"
        :alt="attachment.filename"
        class="h-full w-full object-cover transition-transform group-hover:scale-[1.02]"
      >
      <div
        v-else-if="failed"
        class="flex h-full w-full flex-col items-center justify-center gap-1 p-2 text-center text-xs text-muted"
      >
        <UIcon
          name="i-lucide-image-off"
          class="size-5"
        />
        {{ failed }}
      </div>
      <USkeleton
        v-else
        class="h-full w-full"
      />
    </button>

    <UModal
      v-model:open="open"
      :title="attachment.filename"
      :ui="{ content: 'sm:max-w-4xl' }"
    >
      <template #body>
        <img
          v-if="src"
          :src="src"
          :alt="attachment.filename"
          class="mx-auto max-h-[75vh] w-auto rounded-lg"
        >
      </template>
      <template #footer>
        <div class="flex w-full items-center justify-between gap-3">
          <span class="text-xs text-muted">{{ attachment.content_type }} · {{ formatFileSize(attachment.size) }}</span>
          <UButton
            icon="i-lucide-download"
            size="sm"
            @click="onDownload"
          >
            Download
          </UButton>
        </div>
      </template>
    </UModal>
  </div>
</template>
