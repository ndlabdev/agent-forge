<script setup lang="ts">
import { PROVIDER_OPTIONS, PROVIDER_LABELS, PROVIDER_KEY_PLACEHOLDERS } from '~/utils/constants'

defineProps<{
  loading: boolean
}>()

const emit = defineEmits<{
  save: [provider: string, key: string]
  cancel: []
}>()

const selectedProvider = ref('anthropic')
const newApiKey = ref('')

const providerLabel = computed(() => PROVIDER_LABELS[selectedProvider.value] ?? selectedProvider.value)
const placeholder = computed(() => PROVIDER_KEY_PLACEHOLDERS[selectedProvider.value] ?? 'Enter API key...')

function handleSave() {
  const trimmed = newApiKey.value.trim()
  if (!trimmed) return
  emit('save', selectedProvider.value, trimmed)
  newApiKey.value = ''
}

function handleCancel() {
  newApiKey.value = ''
  selectedProvider.value = 'anthropic'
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
          Add {{ providerLabel }} API Key
        </p>
        <p class="text-xs text-muted">
          Your key is encrypted before storage and never logged.
        </p>
      </div>
    </div>

    <USelect
      v-model="selectedProvider"
      :items="PROVIDER_OPTIONS"
      size="lg"
      icon="i-lucide-building-2"
      class="mb-3"
    />

    <UInput
      v-model="newApiKey"
      type="password"
      :placeholder="placeholder"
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
