<script setup lang="ts">
type ConfirmColor = 'error' | 'primary' | 'secondary' | 'success' | 'info' | 'warning' | 'neutral'

const props = defineProps<{
  open: boolean
  title: string
  description: string
  subtitle?: string
  icon?: string
  confirmLabel?: string
  confirmColor?: ConfirmColor
  loading?: boolean
}>()

defineEmits<{
  'close': []
  'confirm': []
  'after:leave': []
}>()

const COLOR_CONFIG: Record<ConfirmColor, { icon: string, bg: string, text: string }> = {
  error: { icon: 'i-lucide-triangle-alert', bg: 'bg-red-100 dark:bg-red-900/30', text: 'text-red-600 dark:text-red-400' },
  warning: { icon: 'i-lucide-triangle-alert', bg: 'bg-amber-100 dark:bg-amber-900/30', text: 'text-amber-600 dark:text-amber-400' },
  success: { icon: 'i-lucide-circle-check', bg: 'bg-green-100 dark:bg-green-900/30', text: 'text-green-600 dark:text-green-400' },
  info: { icon: 'i-lucide-info', bg: 'bg-blue-100 dark:bg-blue-900/30', text: 'text-blue-600 dark:text-blue-400' },
  primary: { icon: 'i-lucide-circle-help', bg: 'bg-primary-100 dark:bg-primary-900/30', text: 'text-primary' },
  secondary: { icon: 'i-lucide-circle-help', bg: 'bg-gray-100 dark:bg-gray-800/50', text: 'text-muted' },
  neutral: { icon: 'i-lucide-circle-help', bg: 'bg-gray-100 dark:bg-gray-800/50', text: 'text-muted' }
}

const color = computed(() => props.confirmColor ?? 'error')
const config = computed(() => COLOR_CONFIG[color.value])
const iconName = computed(() => props.icon ?? config.value.icon)
</script>

<template>
  <UModal
    :open="open"
    @close="$emit('close')"
    @after:leave="$emit('after:leave')"
  >
    <template #content>
      <div class="p-6 space-y-4">
        <div class="flex items-center gap-3">
          <div
            class="flex items-center justify-center size-10 rounded-xl shrink-0"
            :class="config.bg"
          >
            <UIcon
              :name="iconName"
              class="size-5"
              :class="config.text"
            />
          </div>
          <div>
            <h3 class="text-base font-semibold">
              {{ title }}
            </h3>
            <p class="text-xs text-muted mt-0.5">
              {{ subtitle ?? 'This action cannot be undone' }}
            </p>
          </div>
        </div>

        <p class="text-sm text-muted">
          {{ description }}
        </p>

        <div class="flex justify-end gap-2">
          <UButton
            label="Cancel"
            color="neutral"
            variant="ghost"
            @click="$emit('close')"
          />
          <UButton
            :label="confirmLabel ?? 'Confirm'"
            :color="color"
            :loading="loading"
            @click="$emit('confirm')"
          />
        </div>
      </div>
    </template>
  </UModal>
</template>
