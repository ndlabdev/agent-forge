<script setup lang="ts">
import type { WidgetConfig } from '~/types/widget'

const props = defineProps<{
  config: WidgetConfig
  allowedDomains: string[]
  loading: boolean
}>()

const emit = defineEmits<{
  save: [config: WidgetConfig, domains: string[]]
}>()

// logo_url is string|null on the wire but the input needs a plain string.
const form = reactive<Omit<WidgetConfig, 'logo_url'> & { logo_url: string }>({
  primary_color: props.config.primary_color,
  position: props.config.position,
  welcome_message: props.config.welcome_message,
  placeholder_text: props.config.placeholder_text,
  title: props.config.title,
  logo_url: props.config.logo_url ?? ''
})

const domainsText = ref(props.allowedDomains.join('\n'))

watch(() => props.config, (c) => {
  Object.assign(form, c)
})

watch(() => props.allowedDomains, (d) => {
  domainsText.value = d.join('\n')
})

const POSITION_OPTIONS = [
  { value: 'bottom-right', label: 'Bottom Right' },
  { value: 'bottom-left', label: 'Bottom Left' }
]

function handleSave() {
  const domains = domainsText.value
    .split('\n')
    .map(d => d.trim())
    .filter(Boolean)
  emit('save', { ...form }, domains)
}
</script>

<template>
  <div class="rounded-xl border border-default bg-default p-5 sm:p-6 space-y-5">
    <div class="flex items-center gap-3">
      <div class="flex items-center justify-center size-10 rounded-xl bg-indigo-100 dark:bg-indigo-900/30">
        <UIcon
          name="i-lucide-palette"
          class="size-5 text-indigo-600 dark:text-indigo-400"
        />
      </div>
      <div>
        <p class="text-sm font-semibold">
          Widget Configuration
        </p>
        <p class="text-xs text-muted mt-0.5">
          Customize the appearance and behavior of your embedded chat widget.
        </p>
      </div>
    </div>

    <div class="grid grid-cols-1 sm:grid-cols-2 gap-4">
      <UFormField label="Title">
        <UInput
          v-model="form.title"
          placeholder="Chat"
          icon="i-lucide-type"
          class="w-full"
        />
      </UFormField>

      <UFormField label="Position">
        <USelect
          v-model="form.position"
          :items="POSITION_OPTIONS"
          icon="i-lucide-layout"
          class="w-full"
        />
      </UFormField>

      <UFormField label="Primary Color">
        <div class="flex items-center gap-2">
          <input
            v-model="form.primary_color"
            type="color"
            class="size-9 rounded-lg border border-default cursor-pointer"
          >
          <UInput
            v-model="form.primary_color"
            placeholder="#6366f1"
            class="flex-1"
          />
        </div>
      </UFormField>

      <UFormField label="Logo URL (optional)">
        <UInput
          v-model="form.logo_url"
          placeholder="https://example.com/logo.png"
          icon="i-lucide-image"
          class="w-full"
        />
      </UFormField>
    </div>

    <UFormField label="Welcome Message">
      <UInput
        v-model="form.welcome_message"
        placeholder="Hi! How can I help you?"
        icon="i-lucide-message-circle"
        class="w-full"
      />
    </UFormField>

    <UFormField label="Placeholder Text">
      <UInput
        v-model="form.placeholder_text"
        placeholder="Type a message..."
        icon="i-lucide-text-cursor"
        class="w-full"
      />
    </UFormField>

    <UFormField
      label="Allowed Domains"
      description="Sites that may show the widget (and their subdomains), one per line, e.g. example.com. Empty: any site."
    >
      <UTextarea
        v-model="domainsText"
        placeholder="example.com&#10;app.example.com"
        :rows="3"
        class="w-full font-mono text-xs"
      />
    </UFormField>

    <div class="flex justify-end">
      <UButton
        label="Save Configuration"
        icon="i-lucide-check"
        size="sm"
        :loading="loading"
        @click="handleSave"
      />
    </div>
  </div>
</template>
