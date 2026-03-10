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
  <div class="rounded-xl border border-default bg-default p-5 sm:p-6">
    <div class="flex items-center gap-3 mb-5">
      <div class="flex items-center justify-center size-10 rounded-xl bg-emerald-100 dark:bg-emerald-900/30">
        <UIcon
          name="i-lucide-key-round"
          class="size-5 text-emerald-600 dark:text-emerald-400"
        />
      </div>
      <div>
        <p class="text-sm font-semibold">
          Add {{ providerLabel }} API Key
        </p>
        <p class="text-xs text-muted mt-0.5">
          Your key is encrypted before storage and never logged.
        </p>
      </div>
    </div>

    <div class="space-y-4">
      <UFormField label="Provider">
        <USelect
          v-model="selectedProvider"
          :items="PROVIDER_OPTIONS"
          icon="i-lucide-building-2"
          class="w-full"
        />
      </UFormField>

      <UFormField label="API Key">
        <UInput
          v-model="newApiKey"
          type="password"
          :placeholder="placeholder"
          icon="i-lucide-key"
          class="w-full"
        />
      </UFormField>
    </div>

    <div class="flex items-center gap-2 mt-5">
      <UButton
        label="Save Key"
        icon="i-lucide-shield-check"
        size="sm"
        :loading="loading"
        :disabled="!newApiKey.trim()"
        @click="handleSave"
      />
      <UButton
        label="Cancel"
        variant="ghost"
        color="neutral"
        size="sm"
        @click="handleCancel"
      />
    </div>
  </div>
</template>
