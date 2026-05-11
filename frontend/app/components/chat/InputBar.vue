<script setup lang="ts">
const props = defineProps<{
  disabled?: boolean
  placeholder?: string
}>()

const emit = defineEmits<{
  send: [content: string]
}>()

const text = ref('')

function onSend() {
  const trimmed = text.value.trim()
  if (!trimmed || props.disabled) return
  emit('send', trimmed)
  text.value = ''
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
  <div class="border-t border-default p-3">
    <div class="flex gap-2 items-end">
      <UTextarea
        v-model="text"
        :rows="1"
        :maxrows="8"
        autoresize
        :placeholder="placeholder ?? 'Message the agent... (Shift+Enter for new line)'"
        :disabled="disabled"
        class="flex-1"
        @keydown="onKeydown"
      />
      <UButton
        icon="i-lucide-send"
        :loading="disabled"
        :disabled="!text.trim()"
        size="md"
        :aria-label="'Send message'"
        @click="onSend"
      />
    </div>
  </div>
</template>
