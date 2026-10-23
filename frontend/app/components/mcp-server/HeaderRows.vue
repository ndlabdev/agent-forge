<script setup lang="ts">
import { headerProblem, type HeaderRow } from '~/utils/mcp'

/** Extra headers, one row each — sent with every request, saved encrypted.
 * ``saved``: the names already set (values hidden); each can be removed or
 * replaced (a new row with its name). */
const rows = defineModel<HeaderRow[]>({ required: true })
const keep = defineModel<string[]>('keep', { default: () => [] })
const props = defineProps<{ saved?: string[], scope: 'personal' | 'org', refs?: Record<string, string> }>()

const MAX = 20
const total = computed(() => keep.value.length + rows.value.length)
const replaced = computed(() => new Set(rows.value.map(r => r.name.trim().toLowerCase())))

function add() {
  if (total.value < MAX) rows.value = [...rows.value, { name: '', value: '' }]
}
function removeRow(i: number) {
  rows.value = rows.value.filter((_, j) => j !== i)
}
function toggleSaved(name: string) {
  keep.value = keep.value.includes(name) ? keep.value.filter(n => n !== name) : [...keep.value, name]
}
</script>

<template>
  <fieldset class="space-y-2">
    <legend class="text-sm font-medium">
      Extra headers
    </legend>
    <p class="text-xs text-toned">
      Sent with every request to the server. A value is taken from Secrets, or typed and saved encrypted; it is never shown again.
    </p>
    <ul
      v-if="props.saved?.length"
      class="space-y-1.5"
    >
      <li
        v-for="name in props.saved"
        :key="name"
        class="flex flex-wrap items-center gap-2 text-sm"
      >
        <span
          class="font-mono"
          :class="keep.includes(name) && !replaced.has(name.toLowerCase()) ? '' : 'line-through text-toned'"
        >{{ name }}</span>
        <span class="text-toned">{{ props.refs?.[name] ? `from secret ${props.refs[name]}` : '••••••••' }}</span>
        <span
          v-if="replaced.has(name.toLowerCase())"
          class="text-xs text-toned"
        >replaced below</span>
        <UButton
          size="xs"
          color="neutral"
          variant="ghost"
          :label="keep.includes(name) ? 'Remove' : 'Keep'"
          :aria-label="keep.includes(name) ? `Remove header ${name}` : `Keep header ${name}`"
          @click="toggleSaved(name)"
        />
      </li>
    </ul>
    <div
      v-for="(row, i) in rows"
      :key="i"
      class="flex flex-col sm:flex-row gap-2 sm:items-start"
    >
      <UFormField
        :error="headerProblem(row) ?? undefined"
        class="sm:w-56 shrink-0"
      >
        <UInput
          v-model="row.name"
          placeholder="Name, e.g. X-Team"
          :aria-label="`Header ${i + 1} name`"
          class="w-full font-mono"
        />
      </UFormField>
      <div class="flex gap-2 flex-1 min-w-0">
        <McpServerSecretInput
          v-model="row.value"
          :label="`Header ${i + 1} value`"
          :scope="scope"
          placeholder="Value"
          compact
          class="flex-1 min-w-0"
        />
        <UButton
          icon="i-lucide-x"
          color="neutral"
          variant="ghost"
          size="sm"
          :aria-label="`Remove header ${row.name || i + 1}`"
          @click="removeRow(i)"
        />
      </div>
    </div>
    <UButton
      icon="i-lucide-plus"
      size="xs"
      color="neutral"
      variant="outline"
      label="Add header"
      :disabled="total >= MAX"
      @click="add"
    />
  </fieldset>
</template>
