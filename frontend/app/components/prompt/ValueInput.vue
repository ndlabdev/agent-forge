<script setup lang="ts">
import type { PromptVariable } from '~/types/prompt'

/** A value for one of a prompt's variables, the way its kind asks for it:
 * one line, a block of text, or one of its options. Empty = its default. */
const props = defineProps<{ variable: PromptVariable, id?: string }>()
const model = defineModel<string | undefined>()

// USelect has no empty value: this stands for "use the default".
const DEFAULT = '__default__'
const items = computed(() => [
  { label: props.variable.default ? `Default (${props.variable.default})` : props.variable.required ? 'Pick one' : '(none)', value: DEFAULT },
  ...(props.variable.options ?? []).map(o => ({ label: o, value: o }))
])
const hint = computed(() => props.variable.example || props.variable.default || '')
</script>

<template>
  <USelect
    v-if="variable.type === 'choice'"
    :id="id"
    :model-value="model || DEFAULT"
    :items="items"
    class="w-full"
    @update:model-value="(v: string) => model = v === DEFAULT ? '' : v"
  />
  <UTextarea
    v-else-if="variable.type === 'long_text'"
    :id="id"
    v-model="model"
    :placeholder="hint"
    :rows="3"
    autoresize
    :maxrows="10"
    class="w-full"
  />
  <UInput
    v-else
    :id="id"
    v-model="model"
    :placeholder="hint"
    class="w-full"
  />
</template>
