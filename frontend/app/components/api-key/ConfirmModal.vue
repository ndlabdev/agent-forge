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
</script>

<template>
  <UModal
    :open="open"
    @close="$emit('close')"
    @after:leave="$emit('after:leave')"
  >
    <template #content>
      <UCard>
        <template #header>
          <h3 class="text-base font-semibold">
            {{ title }}
          </h3>
        </template>

        <p
          v-if="action?.type === 'delete'"
          class="text-sm text-muted"
        >
          Are you sure you want to delete the API key <strong class="font-mono">{{ action.hint }}</strong>?
          This action cannot be undone.
        </p>
        <p
          v-else-if="action?.isActive"
          class="text-sm text-muted"
        >
          Disabling <strong class="font-mono">{{ action.hint }}</strong> will switch your agent runs back to using credits.
          You can re-enable it at any time.
        </p>
        <p
          v-else
          class="text-sm text-muted"
        >
          Enabling <strong class="font-mono">{{ action?.hint }}</strong> will use your own Anthropic key for agent runs.
          No credits will be deducted while active.
        </p>

        <template #footer>
          <div class="flex justify-end gap-3">
            <UButton
              color="neutral"
              variant="outline"
              @click="$emit('close')"
            >
              Cancel
            </UButton>
            <UButton
              :color="confirmColor"
              :loading="loading"
              @click="$emit('confirm')"
            >
              {{ confirmLabel }}
            </UButton>
          </div>
        </template>
      </UCard>
    </template>
  </UModal>
</template>
