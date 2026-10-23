<script setup lang="ts">
import { secretOf, secretRef } from '~/utils/mcp'

/** A credential: typed in (saved encrypted), or taken from Secrets — then
 * only the secret's name is saved (``{{NAME}}``) and its value is read at
 * each use, from the server's scope (backend tools/mcp/headers.py). */
const value = defineModel<string>({ required: true })
const props = defineProps<{
  label: string
  /** Whose secrets: the server's scope. */
  scope: 'personal' | 'org'
  placeholder?: string
  /** A value is saved already (it never comes back): empty keeps it. */
  saved?: boolean
  /** The secret the saved value comes from, if any. */
  savedSecret?: string | null
  /** In a row of fields: the label is for screen readers only. */
  compact?: boolean
}>()

const { data } = useSecretsQuery()
const names = computed(() => (data.value?.data ?? [])
  .filter(s => s.is_active && s.scope === props.scope)
  .map(s => s.name))
// Secrets first (a key kept once, used everywhere) — unless a typed value is saved.
const mode = ref<'secret' | 'typed'>(secretOf(value.value) || props.savedSecret || !props.saved ? 'secret' : 'typed')
const chosen = computed({
  get: () => secretOf(value.value) ?? undefined,
  set: (name: string | undefined) => { value.value = name ? secretRef(name) : '' }
})
watch(mode, (m) => {
  if (m === 'typed' && secretOf(value.value)) value.value = ''
  if (m === 'secret' && !secretOf(value.value)) value.value = ''
})
</script>

<template>
  <UFormField
    :label="compact ? undefined : label"
    :hint="saved ? (savedSecret ? `Saved — from secret ${savedSecret}` : 'Saved — leave empty to keep it') : undefined"
  >
    <div class="flex flex-col sm:flex-row gap-2">
      <USelect
        v-model="mode"
        :items="[{ label: 'From Secrets', value: 'secret' }, { label: 'Type it', value: 'typed' }]"
        :aria-label="`Where ${label.toLowerCase()} comes from`"
        class="sm:w-40 shrink-0"
      />
      <USelect
        v-if="mode === 'secret'"
        v-model="chosen"
        :items="names"
        :placeholder="names.length ? (saved ? 'Keep the saved one' : 'Choose a secret') : 'No secrets here yet'"
        :aria-label="`${label}: secret`"
        :ui="{ placeholder: 'text-toned' }"
        class="flex-1 min-w-0"
      />
      <UInput
        v-else
        v-model="value"
        type="password"
        autocomplete="off"
        :placeholder="saved ? '•••••••• (unchanged)' : placeholder"
        :aria-label="label"
        class="flex-1 min-w-0"
      />
    </div>
    <p
      v-if="mode === 'secret' && !names.length"
      class="mt-1 text-xs text-toned"
    >
      Add one in <NuxtLink
        to="/settings/secrets"
        class="underline"
      >Settings → Secrets</NuxtLink>{{ scope === 'org' ? ' (the organization\'s)' : '' }}. Its value is read each time the server is called.
    </p>
  </UFormField>
</template>
