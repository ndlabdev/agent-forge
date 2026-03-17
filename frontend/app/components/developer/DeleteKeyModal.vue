<script setup lang="ts">
defineProps<{
  open: boolean
  keyName: string
  loading: boolean
}>()

const emit = defineEmits<{
  close: []
  confirm: []
}>()
</script>

<template>
  <UModal
    :open="open"
    @update:open="val => { if (!val) emit('close') }"
  >
    <template #header>
      <div class="flex items-center gap-3">
        <div class="flex items-center justify-center size-10 rounded-xl bg-red-100 dark:bg-red-900/30">
          <UIcon
            name="i-lucide-trash-2"
            class="size-5 text-red-600 dark:text-red-400"
          />
        </div>
        <div>
          <h3 class="text-base font-semibold">
            Delete API Key
          </h3>
          <p class="text-xs text-muted mt-0.5">
            This action cannot be undone
          </p>
        </div>
      </div>
    </template>

    <template #body>
      <p class="text-sm text-muted">
        Are you sure you want to delete <span class="font-semibold text-default">{{ keyName }}</span>? Any applications using this key will immediately lose access.
      </p>
    </template>

    <template #footer>
      <div class="flex justify-end gap-2">
        <UButton
          label="Cancel"
          color="neutral"
          variant="ghost"
          @click="emit('close')"
        />
        <UButton
          label="Delete Key"
          color="error"
          icon="i-lucide-trash-2"
          :loading="loading"
          @click="emit('confirm')"
        />
      </div>
    </template>
  </UModal>
</template>
