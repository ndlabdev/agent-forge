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

// logo_url is string|null on the wire but the input needs a plain string;
// starters are edited one per line.
type Form = Omit<WidgetConfig, 'logo_url' | 'starters'> & { logo_url: string, starters: string }
function toForm(c: WidgetConfig): Form {
  return {
    primary_color: c.primary_color,
    position: c.position,
    welcome_message: c.welcome_message,
    placeholder_text: c.placeholder_text,
    title: c.title,
    logo_url: c.logo_url ?? '',
    starters: (c.starters ?? []).join('\n'),
    language: c.language ?? 'en',
    show_sources: c.show_sources ?? false
  }
}
const form = reactive<Form>(toForm(props.config))

const domainsText = ref(props.allowedDomains.join('\n'))

watch(() => props.config, (c) => {
  Object.assign(form, toForm(c))
})

const starterLines = computed(() => form.starters.split('\n').map(s => s.trim()).filter(Boolean))
const startersError = computed(() =>
  starterLines.value.length > 4
    ? 'At most 4 questions'
    : starterLines.value.some(s => s.length > 120) ? 'Each question: at most 120 characters' : undefined)
const logoError = computed(() =>
  form.logo_url.trim() && !/^https:\/\/\S+$/.test(form.logo_url.trim()) ? 'An https:// image URL' : undefined)

const LANGUAGE_OPTIONS = [
  { value: 'en', label: 'English' },
  { value: 'vi', label: 'Tiếng Việt' }
]

watch(() => props.allowedDomains, (d) => {
  domainsText.value = d.join('\n')
})

const POSITION_OPTIONS = [
  { value: 'bottom-right', label: 'Bottom Right' },
  { value: 'bottom-left', label: 'Bottom Left' }
]

function handleSave() {
  if (startersError.value || logoError.value) return
  const domains = domainsText.value
    .split('\n')
    .map(d => d.trim())
    .filter(Boolean)
  emit('save', { ...form, logo_url: form.logo_url.trim() || null, starters: starterLines.value }, domains)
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
            aria-label="Primary color"
            class="size-9 rounded-lg border border-default cursor-pointer"
          >
          <UInput
            v-model="form.primary_color"
            placeholder="#6366f1"
            class="flex-1"
          />
        </div>
      </UFormField>

      <UFormField
        label="Logo URL (optional)"
        :error="logoError"
      >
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
      label="Suggested questions (optional)"
      description="Shown before the first message; a visitor taps one to ask it. One per line, at most 4."
      :error="startersError"
    >
      <UTextarea
        v-model="form.starters"
        placeholder="What are your opening hours?&#10;Do you ship abroad?"
        :rows="3"
        class="w-full"
      />
    </UFormField>

    <div class="grid grid-cols-1 sm:grid-cols-2 gap-4">
      <UFormField
        label="Widget language"
        description="Its buttons, notices and messages. The agent answers in the visitor's language."
      >
        <USelect
          v-model="form.language"
          :items="LANGUAGE_OPTIONS"
          icon="i-lucide-languages"
          class="w-full"
        />
      </UFormField>

      <UFormField
        label="Sources"
        description="Show visitors the titles of the knowledge an answer used (never its text)."
      >
        <UCheckbox
          id="widget-show-sources"
          v-model="form.show_sources"
          label="Show sources"
          class="mt-1"
        />
      </UFormField>
    </div>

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
        :disabled="!!startersError || !!logoError"
        @click="handleSave"
      />
    </div>
  </div>
</template>
