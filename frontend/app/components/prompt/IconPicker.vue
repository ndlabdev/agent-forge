<script setup lang="ts">
import { PROMPT_ICONS } from '~/utils/promptLibrary'

/** Pick a prompt's icon from a grid (never type "i-lucide-…"). */
const model = defineModel<string>({ required: true })
const props = defineProps<{ id?: string }>()

const query = ref('')
const shown = computed(() => {
  const q = query.value.trim().toLowerCase()
  return q ? PROMPT_ICONS.filter(i => i.label.toLowerCase().includes(q) || i.name.includes(q)) : PROMPT_ICONS
})
// An icon set before this list (or from the Gallery) stays selectable.
const current = computed(() => PROMPT_ICONS.find(i => i.name === model.value))
</script>

<template>
  <div class="space-y-2">
    <UInput
      :id="props.id"
      v-model="query"
      icon="i-lucide-search"
      placeholder="Search icons"
      aria-label="Search icons"
      size="sm"
      class="w-full sm:w-64"
    />
    <div
      role="group"
      aria-label="Icon"
      class="grid grid-cols-6 sm:grid-cols-8 gap-1.5"
    >
      <button
        v-if="!current && model"
        type="button"
        aria-pressed="true"
        :aria-label="`Current icon (${model.replace('i-lucide-', '')})`"
        class="flex items-center justify-center size-10 rounded-lg ring-2 ring-primary bg-primary/10"
      >
        <UIcon
          :name="model"
          class="size-5"
        />
      </button>
      <button
        v-for="icon in shown"
        :key="icon.name"
        type="button"
        :aria-pressed="model === icon.name"
        :aria-label="icon.label"
        :title="icon.label"
        class="flex items-center justify-center size-10 rounded-lg border border-default hover:bg-elevated focus-visible:outline-2 focus-visible:outline-primary"
        :class="model === icon.name ? 'ring-2 ring-primary bg-primary/10 border-transparent' : ''"
        @click="model = icon.name"
      >
        <UIcon
          :name="icon.name"
          class="size-5"
        />
      </button>
    </div>
    <p
      v-if="!shown.length"
      class="text-sm text-toned"
    >
      No icon matches “{{ query }}”.
    </p>
  </div>
</template>
