<script setup lang="ts">
import { useUserTier } from '~/composables/useUserTier'

const props = defineProps<{
  disabled?: boolean
  placeholder?: string
}>()

const emit = defineEmits<{
  send: [payload: { content: string, files: File[] }]
}>()

const { tier: userTier } = useUserTier()

const text = ref('')
const files = ref<File[]>([])
const showAttachments = ref(false)

function onSend() {
  const trimmed = text.value.trim()
  if (!trimmed || props.disabled) return
  emit('send', { content: trimmed, files: files.value })
  text.value = ''
  files.value = []
  showAttachments.value = false
}

function onKeydown(e: KeyboardEvent) {
  // Enter sends (without shift); Shift+Enter inserts newline
  if (e.key === 'Enter' && !e.shiftKey) {
    e.preventDefault()
    onSend()
  }
}
</script>

<template>
  <div class="border-t border-default p-3 space-y-2">
    <CommonFileDropZone
      v-if="showAttachments || files.length > 0"
      v-model:files="files"
      :tier="userTier"
    />

    <div class="flex gap-2 items-end">
      <UButton
        :icon="showAttachments || files.length > 0 ? 'i-lucide-paperclip' : 'i-lucide-plus'"
        variant="ghost"
        color="neutral"
        size="md"
        :disabled="disabled"
        :aria-label="showAttachments ? 'Hide attachments' : 'Attach files'"
        @click="showAttachments = !showAttachments"
      />
      <UTextarea
        v-model="text"
        :rows="1"
        :maxrows="8"
        autoresize
        :placeholder="placeholder ?? 'Message the agent... (Shift+Enter for new line)'"
        :disabled="disabled"
        class="flex-1 min-w-0"
        @keydown="onKeydown"
      />
      <UButton
        icon="i-lucide-send"
        :loading="disabled"
        :disabled="!text.trim()"
        size="md"
        aria-label="Send message"
        @click="onSend"
      />
    </div>
  </div>
</template>
