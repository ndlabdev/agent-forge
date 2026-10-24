<script setup lang="ts">
import { PARAM_TYPES, type ParamRow } from '~/utils/customTool'

/** What the model gives the tool: one row per parameter — used as
 * {{name}} in the request. The description is what the model reads. */
const rows = defineModel<ParamRow[]>({ required: true })

const TYPES = PARAM_TYPES.map(t => ({ label: { string: 'Text', number: 'Number', integer: 'Whole number', boolean: 'Yes / no' }[t], value: t }))

function add(name = '') {
  rows.value = [...rows.value, { name, type: 'string', required: true, description: '', choices: '' }]
}
function remove(i: number) {
  rows.value = rows.value.filter((_, j) => j !== i)
}
const nameError = (name: string) => name && !/^[A-Za-z_][A-Za-z0-9_]{0,63}$/.test(name) ? 'Letters, digits and _' : undefined
defineExpose({ add })
</script>

<template>
  <div
    class="space-y-3"
    data-testid="param-rows"
  >
    <p
      v-if="!rows.length"
      class="text-sm text-toned"
    >
      No parameters: the model calls it as it is.
    </p>
    <div
      v-for="(p, i) in rows"
      :key="i"
      class="rounded-xl border border-default p-3 space-y-2"
    >
      <div class="grid grid-cols-1 sm:grid-cols-[1fr_10rem_auto_auto] gap-2 items-start">
        <UFormField :error="nameError(p.name)">
          <UInput
            v-model="p.name"
            placeholder="Name, e.g. city"
            :aria-label="`Parameter ${i + 1} name`"
            class="w-full font-mono"
          />
        </UFormField>
        <USelect
          v-model="p.type"
          :items="TYPES"
          :aria-label="`Parameter ${i + 1} type`"
        />
        <label class="inline-flex items-center gap-2 text-sm h-8">
          <input
            v-model="p.required"
            type="checkbox"
            class="size-4 accent-(--ui-primary)"
          >
          Required
        </label>
        <UButton
          icon="i-lucide-x"
          color="neutral"
          variant="ghost"
          size="sm"
          :aria-label="`Remove parameter ${p.name || i + 1}`"
          @click="remove(i)"
        />
      </div>
      <UInput
        v-model="p.description"
        placeholder="What it is — the model reads this, e.g. “City name, in English”"
        :aria-label="`Parameter ${i + 1} description`"
        class="w-full"
      />
      <UInput
        v-if="p.type !== 'boolean'"
        v-model="p.choices"
        placeholder="Allowed values, comma separated (optional)"
        :aria-label="`Parameter ${i + 1} allowed values`"
        class="w-full"
      />
    </div>
    <UButton
      icon="i-lucide-plus"
      size="xs"
      color="neutral"
      variant="outline"
      label="Add parameter"
      :disabled="rows.length >= 50"
      @click="add()"
    />
  </div>
</template>
