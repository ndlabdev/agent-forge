<script setup lang="ts">
defineProps<{
  open: boolean
  title: string
  description: string
  confirmLabel?: string
  confirmColor?: 'error' | 'primary' | 'secondary' | 'success' | 'info' | 'warning' | 'neutral'
  loading?: boolean
}>()

defineEmits<{
  'close': []
  'confirm': []
  'after:leave': []
}>()
</script>

<template>
  <UModal
    :open="open"
    @close="$emit('close')"
    @after:leave="$emit('after:leave')"
  >
    <template #header>
      <h3 class="text-base font-semibold">
        {{ title }}
      </h3>
    </template>
    <template #body>
      <p class="text-sm text-muted">
        {{ description }}
      </p>
    </template>
    <template #footer>
      <div class="flex justify-end gap-2">
        <UButton
          color="neutral"
          variant="outline"
          @click="$emit('close')"
        >
          Cancel
        </UButton>
        <UButton
          :color="confirmColor ?? 'error'"
          :loading="loading"
          @click="$emit('confirm')"
        >
          {{ confirmLabel ?? 'Confirm' }}
        </UButton>
      </div>
    </template>
  </UModal>
</template>
