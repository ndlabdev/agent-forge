<script setup lang="ts">
import type { CustomToolTestResponse } from '~/types/custom-tool'
import type { ParamRow } from '~/utils/customTool'

/** Run a tool with values for its parameters, as a model would call it. */
const props = defineProps<{
  params: ParamRow[]
  loading?: boolean
  result: CustomToolTestResponse | null
  /** Values to start from (its saved test input). */
  initial?: Record<string, unknown> | null
  disabled?: boolean
  label?: string
}>()
const emit = defineEmits<{ run: [args: Record<string, unknown>] }>()

const values = ref<Record<string, string | boolean>>({})
watch(() => props.params.map(p => p.name).join(','), () => {
  const next: Record<string, string | boolean> = {}
  for (const p of props.params) {
    const start = props.initial?.[p.name]
    next[p.name] = values.value[p.name] ?? (p.type === 'boolean' ? start === true : start == null ? '' : String(start))
  }
  values.value = next
}, { immediate: true })

const named = computed(() => props.params.filter(p => p.name.trim()))
const choices = (p: ParamRow) => p.choices.split(',').map(c => c.trim()).filter(Boolean)

/** The arguments as a model would send them: typed, empty optional ones left out. */
function args(): Record<string, unknown> {
  const out: Record<string, unknown> = {}
  for (const p of named.value) {
    const v = values.value[p.name]
    if (p.type === 'boolean') {
      out[p.name] = v === true
      continue
    }
    if (v === '' || v == null) continue
    out[p.name] = p.type === 'number' || p.type === 'integer' ? Number(v) : v
  }
  return out
}
</script>

<template>
  <div
    class="space-y-3"
    data-testid="tool-runner"
  >
    <div
      v-if="named.length"
      class="space-y-2"
    >
      <UFormField
        v-for="p in named"
        :key="p.name"
        :label="p.name + (p.required ? '' : ' (optional)')"
        :help="p.description || undefined"
      >
        <USwitch
          v-if="p.type === 'boolean'"
          :model-value="values[p.name] === true"
          :aria-label="p.name"
          @update:model-value="(v: boolean) => values[p.name] = v"
        />
        <USelect
          v-else-if="choices(p).length"
          :model-value="String(values[p.name] ?? '')"
          :items="choices(p)"
          :aria-label="p.name"
          class="w-full"
          @update:model-value="(v: string) => values[p.name] = v"
        />
        <UInput
          v-else
          :model-value="String(values[p.name] ?? '')"
          :type="p.type === 'string' ? 'text' : 'number'"
          :aria-label="p.name"
          class="w-full"
          @update:model-value="(v: string | number) => values[p.name] = String(v)"
        />
      </UFormField>
    </div>
    <p
      v-else
      class="text-sm text-toned"
    >
      It has no parameters.
    </p>
    <UButton
      :label="label ?? 'Send'"
      icon="i-lucide-play"
      :loading="loading"
      :disabled="disabled"
      @click="emit('run', args())"
    />
    <CustomToolResult
      v-if="result"
      :result="result"
    />
  </div>
</template>
