<script setup lang="ts">
const props = defineProps<{
  open: boolean
  action: { type: 'toggle' | 'delete', hint: string, isActive: boolean } | null
  loading: boolean
}>()

defineEmits<{
  'close': []
  'confirm': []
  'after:leave': []
}>()

const title = computed(() => {
  if (props.action?.type === 'delete') return 'Delete API Key'
  return props.action?.isActive ? 'Disable API Key' : 'Enable API Key'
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
  <UModal
    :open="open"
    @close="$emit('close')"
    @after:leave="$emit('after:leave')"
  >
    <template #content>
      <div class="p-6 space-y-4">
        <div class="flex items-center gap-3">
          <div
            class="flex items-center justify-center size-10 rounded-xl"
            :class="action?.type === 'delete'
              ? 'bg-red-100 dark:bg-red-900/30'
              : 'bg-primary-100 dark:bg-primary-900/30'"
          >
            <UIcon
              :name="confirmIcon"
              class="size-5"
              :class="action?.type === 'delete'
                ? 'text-red-500'
                : 'text-primary'"
            />
          </div>
          <div>
            <h3 class="text-base font-semibold">
              {{ title }}
            </h3>
            <p class="text-xs text-muted mt-0.5">
              Key: <span class="font-mono">{{ action?.hint }}</span>
            </p>
          </div>
        </div>

        <p
          v-if="action?.type === 'delete'"
          class="text-sm text-muted"
        >
          This API key will be permanently deleted. Your agent runs will switch back to using credits. This action cannot be undone.
        </p>
        <p
          v-else-if="action?.isActive"
          class="text-sm text-muted"
        >
          Disabling this key will switch your agent runs back to using credits. You can re-enable it at any time.
        </p>
        <p
          v-else
          class="text-sm text-muted"
        >
          Enabling this key will use your own API key for agent runs. No credits will be deducted while active.
        </p>

        <div class="flex justify-end gap-2">
          <UButton
            label="Cancel"
            color="neutral"
            variant="outline"
            @click="$emit('close')"
          />
          <UButton
            :label="confirmLabel"
            :icon="confirmIcon"
            :color="confirmColor"
            :loading="loading"
            @click="$emit('confirm')"
          />
        </div>
      </div>
    </template>
  </UModal>
</template>
