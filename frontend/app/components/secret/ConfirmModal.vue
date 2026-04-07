<script setup lang="ts">
const props = defineProps<{
  open: boolean
  action: { type: 'toggle' | 'delete', name: string, isActive: boolean } | null
  loading: boolean
}>()

defineEmits<{
  'close': []
  'confirm': []
  'after:leave': []
}>()

const title = computed(() => {
  if (props.action?.type === 'delete') return 'Delete Secret'
  return props.action?.isActive ? 'Disable Secret' : 'Enable Secret'
})

const description = computed(() => {
  if (props.action?.type === 'delete') return 'This secret will be permanently deleted. Any tools referencing this secret will no longer have access to its value. This action cannot be undone.'
  if (props.action?.isActive) return 'Disabling this secret will prevent tools from accessing its value. You can re-enable it at any time.'
  return 'Enabling this secret will make its value available to tools that reference it.'
})

const confirmLabel = computed(() => {
  if (props.action?.type === 'delete') return 'Delete'
  return props.action?.isActive ? 'Disable' : 'Enable'
})

const confirmColor = computed(() =>
  props.action?.type === 'delete' ? 'error' as const : 'primary' as const
)

const confirmIcon = computed(() =>
  props.action?.type === 'delete' ? 'i-lucide-trash-2' : props.action?.isActive ? 'i-lucide-pause' : 'i-lucide-play'
)
</script>

<template>
  <CommonConfirmModal
    :open="open"
    :title="title"
    :description="description"
    :subtitle="`Secret: ${action?.name ?? ''}`"
    :icon="confirmIcon"
    :confirm-label="confirmLabel"
    :confirm-color="confirmColor"
    :loading="loading"
    @close="$emit('close')"
    @confirm="$emit('confirm')"
    @after:leave="$emit('after:leave')"
  />
</template>
