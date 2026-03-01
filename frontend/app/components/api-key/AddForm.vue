<script setup lang="ts">
defineProps<{
  loading: boolean
}>()

const emit = defineEmits<{
  save: [key: string]
  cancel: []
}>()

const newApiKey = ref('')

function handleSave() {
  const trimmed = newApiKey.value.trim()
  if (!trimmed) return
  emit('save', trimmed)
  newApiKey.value = ''
}

function handleCancel() {
  newApiKey.value = ''
  emit('cancel')
}
</script>

<template>
  <div class="rounded-2xl border-2 border-dashed border-emerald-300 dark:border-emerald-700 bg-emerald-50/50 dark:bg-emerald-950/20 p-5 sm:p-6">
    <div class="flex items-center gap-2.5 mb-4">
      <div class="flex items-center justify-center w-9 h-9 rounded-lg bg-emerald-100 dark:bg-emerald-900/40">
        <UIcon
          name="i-lucide-key-round"
          class="w-4.5 h-4.5 text-emerald-600 dark:text-emerald-400"
        />
      </div>
      <div>
        <p class="text-sm font-semibold">
          Add Anthropic API Key
        </p>
        <p class="text-xs text-muted">
          Your key is encrypted before storage and never logged.
        </p>
      </div>
    </div>

    <UInput
      v-model="newApiKey"
      type="password"
      placeholder="sk-ant-api03-..."
      size="lg"
      icon="i-lucide-key"
      class="mb-4"
    />

    <div class="flex items-center gap-2">
      <UButton
        label="Save Key"
        icon="i-lucide-shield-check"
        :loading="loading"
        :disabled="!newApiKey.trim()"
        @click="handleSave"
      />
      <UButton
        label="Cancel"
        variant="ghost"
        color="neutral"
        @click="handleCancel"
      />
    </div>
  </div>
</template>
