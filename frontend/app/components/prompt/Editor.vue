<script setup lang="ts">
import type { PromptVariable } from '~/types/prompt'

const props = defineProps<{
  modelValue: string
  variables: PromptVariable[]
}>()

const emit = defineEmits<{
  'update:modelValue': [value: string]
  'auto-detect': [names: string[]]
}>()

const VAR_RE = /\{\{\s*([a-zA-Z_][a-zA-Z0-9_]*)\s*\}\}/g

const detectedNames = computed(() => {
  const found = new Set<string>()
  let m: RegExpExecArray | null
  while ((m = VAR_RE.exec(props.modelValue)) !== null) {
    if (m[1]) found.add(m[1])
  }
  return [...found]
})

const undeclared = computed(() =>
  detectedNames.value.filter(n => !props.variables.some(v => v.name === n))
)

const orphaned = computed(() =>
  props.variables
    .map(v => v.name)
    .filter(n => n && !detectedNames.value.includes(n))
)

const charCount = computed(() => props.modelValue.length)
const approxTokens = computed(() => Math.ceil(charCount.value / 4))

function autoAddUndeclared() {
  emit('auto-detect', undeclared.value)
}
</script>

<template>
  <UFormField
    name="content"
    required
  >
    <template #label>
      <div class="flex items-center justify-between w-full gap-3">
        <span class="text-sm font-medium">Content</span>
        <span class="text-xs text-muted font-normal">
          {{ charCount.toLocaleString() }} chars · ~{{ approxTokens.toLocaleString() }} tokens
        </span>
      </div>
    </template>

    <div class="space-y-2">
      <UTextarea
        :model-value="modelValue"
        placeholder="You are a helpful assistant for {{topic}}..."
        :rows="14"
        class="w-full font-mono text-sm"
        autoresize
        @update:model-value="(v: string | number) => emit('update:modelValue', String(v))"
      />

      <UAlert
        v-if="undeclared.length"
        color="warning"
        variant="subtle"
        icon="i-lucide-alert-triangle"
        :title="`${undeclared.length} placeholder(s) not declared: ${undeclared.join(', ')}`"
        :actions="[{
          label: 'Add to variables',
          color: 'warning',
          variant: 'outline',
          onClick: autoAddUndeclared
        }]"
      />

      <UAlert
        v-if="orphaned.length"
        color="info"
        variant="subtle"
        icon="i-lucide-info"
        :title="`Declared but unused: ${orphaned.join(', ')}`"
      />
    </div>
  </UFormField>
</template>
