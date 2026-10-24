<script setup lang="ts">
import type { KeyValue } from '~/utils/customTool'

/** Query parameters or headers, one row each. A value may hold
 * {{parameters}} (the model fills them) and {{SECRETS}} — the Insert menu
 * puts one in. */
const rows = defineModel<KeyValue[]>({ required: true })
const props = defineProps<{
  legend: string
  hint?: string
  /** Its row label: "query parameter", "header". */
  noun: string
  namePlaceholder: string
  params: string[]
  secrets: string[]
  problem?: (row: KeyValue) => string | null
  max: number
}>()

function add() {
  if (rows.value.length < props.max) rows.value = [...rows.value, { name: '', value: '' }]
}
function remove(i: number) {
  rows.value = rows.value.filter((_, j) => j !== i)
}
function insert(i: number, name: string) {
  rows.value = rows.value.map((r, j) => j === i ? { ...r, value: `${r.value}{{${name}}}` } : r)
}
function menu(i: number) {
  return [
    props.params.map(p => ({ label: `{{${p}}}`, description: 'parameter — the model fills it', onSelect: () => insert(i, p) })),
    props.secrets.map(s => ({ label: `{{${s}}}`, description: 'secret — read at each call', onSelect: () => insert(i, s) }))
  ].filter(g => g.length)
}
</script>

<template>
  <fieldset class="space-y-2">
    <legend class="text-sm font-medium">
      {{ legend }}
    </legend>
    <p
      v-if="hint"
      class="text-xs text-toned"
    >
      {{ hint }}
    </p>
    <div
      v-for="(row, i) in rows"
      :key="i"
      class="flex flex-col sm:flex-row gap-2 sm:items-start"
    >
      <UFormField
        :error="problem?.(row) ?? undefined"
        class="sm:w-52 shrink-0"
      >
        <UInput
          v-model="row.name"
          :placeholder="namePlaceholder"
          :aria-label="`${noun} ${i + 1} name`"
          class="w-full font-mono"
        />
      </UFormField>
      <div class="flex gap-2 flex-1 min-w-0">
        <UInput
          v-model="row.value"
          placeholder="Value, or {{parameter}}"
          :aria-label="`${noun} ${i + 1} value`"
          class="flex-1 min-w-0 font-mono"
        />
        <UDropdownMenu
          v-if="params.length || secrets.length"
          :items="menu(i)"
        >
          <UButton
            icon="i-lucide-braces"
            color="neutral"
            variant="outline"
            size="sm"
            :aria-label="`Insert a parameter or secret into ${noun} ${i + 1}`"
          />
        </UDropdownMenu>
        <UButton
          icon="i-lucide-x"
          color="neutral"
          variant="ghost"
          size="sm"
          :aria-label="`Remove ${noun} ${row.name || i + 1}`"
          @click="remove(i)"
        />
      </div>
    </div>
    <UButton
      icon="i-lucide-plus"
      size="xs"
      color="neutral"
      variant="outline"
      :label="`Add ${noun}`"
      :disabled="rows.length >= max"
      @click="add"
    />
  </fieldset>
</template>
