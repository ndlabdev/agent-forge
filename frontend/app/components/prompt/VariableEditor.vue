<script setup lang="ts">
import type { PromptVariable, PromptVariableType } from '~/types/prompt'
import { promptVariableSchema } from '~/validations/prompt'

const variables = defineModel<PromptVariable[]>({ required: true })

function add() {
  variables.value = [
    ...variables.value,
    { name: '', required: false, default: null, description: null, type: 'text', options: null, example: null }
  ]
}

const KINDS = [
  { label: 'Text', value: 'text' },
  { label: 'Long text', value: 'long_text' },
  { label: 'Choice', value: 'choice' }
]
// USelect has no empty value: this stands for "no default".
const NONE = '__none__'

function setKind(variable: PromptVariable, kind: PromptVariableType) {
  variable.type = kind
  if (kind === 'choice') {
    variable.options = variable.options?.length ? variable.options : []
    if (variable.default && !variable.options.includes(variable.default)) variable.default = null
  } else {
    variable.options = null
  }
}

function remove(idx: number) {
  variables.value = variables.value.filter((_, i) => i !== idx)
}
</script>

<template>
  <!-- Not inside a form field: its switches would be named after it. -->
  <div class="space-y-2">
    <div>
      <div class="flex items-start justify-between w-full gap-3">
        <div>
          <span class="text-sm font-medium">Variables</span>
          <p class="text-xs text-toned font-normal mt-0.5">
            Use <span
              v-pre
              class="font-mono px-1 py-px rounded bg-elevated/60"
            >{{name}}</span>
            inside the prompt. Names starting with
            <span class="font-mono px-1 py-px rounded bg-elevated/60">SECRET_</span> are reserved.
          </p>
        </div>
        <UButton
          icon="i-lucide-plus"
          label="Add variable"
          size="xs"
          variant="outline"
          color="neutral"
          :disabled="variables.length >= 30"
          @click="add"
        />
      </div>
    </div>

    <div
      v-if="variables.length === 0"
      class="flex flex-col items-center justify-center gap-1 py-6 border border-dashed border-default rounded-lg text-center"
    >
      <UIcon
        name="i-lucide-variable"
        class="w-5 h-5 text-muted"
      />
      <p class="text-xs text-toned">
        No variables declared. Prompt content will be used as-is.
      </p>
    </div>

    <ul
      v-else
      class="space-y-2"
    >
      <!--
        Each variable row is a NESTED UForm so per-field validation
        (name pattern, length caps, SECRET_ guard) propagates up to the
        parent prompt form automatically. The :name="variables.{idx}"
        path makes errors addressable via dot notation.
      -->
      <li
        v-for="(variable, idx) in variables"
        :key="idx"
      >
        <UForm
          :schema="promptVariableSchema"
          :name="`variables.${idx}`"
          nested
          class="space-y-2.5 p-3 border border-default rounded-lg bg-elevated/20"
        >
          <div class="flex items-start gap-2">
            <UFormField
              label="Name"
              name="name"
              size="xs"
              class="flex-1 min-w-0"
            >
              <UInput
                v-model="variable.name"
                placeholder="topic"
                class="w-full font-mono"
                size="sm"
              />
            </UFormField>
            <UFormField
              label="Kind"
              name="type"
              size="xs"
              class="w-32 shrink-0"
            >
              <USelect
                :model-value="variable.type ?? 'text'"
                :items="KINDS"
                size="sm"
                class="w-full"
                @update:model-value="(t: string) => setKind(variable, t as PromptVariableType)"
              />
            </UFormField>
            <UButton
              icon="i-lucide-x"
              variant="ghost"
              color="error"
              size="xs"
              class="mt-5"
              :aria-label="`Remove ${variable.name || 'this variable'}`"
              @click="remove(idx)"
            />
          </div>
          <UFormField
            v-if="variable.type === 'choice'"
            label="Options"
            :error-pattern="/^options$/"
            size="xs"
            help="Press Enter after each one (2–20)."
          >
            <UInputTags
              :model-value="variable.options ?? []"
              placeholder="friendly"
              size="sm"
              class="w-full"
              @update:model-value="(o: string[]) => variable.options = o"
            />
          </UFormField>
          <div class="grid grid-cols-2 gap-2">
            <UFormField
              label="Default"
              name="default"
              size="xs"
            >
              <USelect
                v-if="variable.type === 'choice'"
                :model-value="variable.default ?? NONE"
                :items="[{ label: '(none)', value: NONE }, ...(variable.options ?? []).map(o => ({ label: o, value: o }))]"
                size="sm"
                class="w-full"
                @update:model-value="(d: string) => variable.default = d === NONE ? null : d"
              />
              <UInput
                v-else
                :model-value="variable.default ?? ''"
                placeholder="(none)"
                class="w-full"
                size="sm"
                @update:model-value="(d: string | number) => variable.default = String(d) || null"
              />
            </UFormField>
            <UFormField
              label="Example"
              name="example"
              size="xs"
            >
              <UInput
                :model-value="variable.example ?? ''"
                placeholder="For previews"
                class="w-full"
                size="sm"
                @update:model-value="(e: string | number) => variable.example = String(e) || null"
              />
            </UFormField>
          </div>
          <UFormField
            label="Description"
            name="description"
            size="xs"
          >
            <UInput
              :model-value="variable.description ?? ''"
              placeholder="What to fill in — shown to whoever uses it"
              class="w-full"
              size="sm"
              @update:model-value="(d: string | number) => variable.description = String(d) || null"
            />
          </UFormField>
          <USwitch
            v-model="variable.required"
            label="Required"
            size="sm"
          />
        </UForm>
      </li>
    </ul>
    <UFormField
      name="variables"
      :error-pattern="/^variables$/"
    />
  </div>
</template>
