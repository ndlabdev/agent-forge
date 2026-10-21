<script setup lang="ts">
import type { PromptVariable } from '~/types/prompt'
import { promptVariableSchema } from '~/validations/prompt'

const variables = defineModel<PromptVariable[]>({ required: true })

function add() {
  variables.value = [
    ...variables.value,
    { name: '', required: false, default: null, description: null }
  ]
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
          class="grid grid-cols-12 gap-2 items-start p-3 border border-default rounded-lg bg-elevated/20"
        >
          <UFormField
            label="Name"
            name="name"
            size="xs"
            class="col-span-12 sm:col-span-3"
          >
            <UInput
              v-model="variable.name"
              placeholder="topic"
              class="w-full font-mono"
              size="sm"
            />
          </UFormField>
          <UFormField
            label="Description"
            name="description"
            size="xs"
            class="col-span-12 sm:col-span-4"
          >
            <UInput
              :model-value="variable.description ?? ''"
              placeholder="What is this for?"
              class="w-full"
              size="sm"
              @update:model-value="(v: string | number) => variable.description = String(v) || null"
            />
          </UFormField>
          <UFormField
            label="Default"
            name="default"
            size="xs"
            class="col-span-8 sm:col-span-3"
          >
            <UInput
              :model-value="variable.default ?? ''"
              placeholder="(none)"
              class="w-full"
              size="sm"
              @update:model-value="(v: string | number) => variable.default = String(v) || null"
            />
          </UFormField>
          <div class="col-span-3 sm:col-span-1 pt-5">
            <USwitch
              v-model="variable.required"
              label="Required"
              size="sm"
            />
          </div>
          <div class="col-span-1 flex justify-end pt-5">
            <UTooltip
              arrow
              text="Remove"
            >
              <UButton
                icon="i-lucide-x"
                variant="ghost"
                color="error"
                size="xs"
                aria-label="Remove variable"
                @click="remove(idx)"
              />
            </UTooltip>
          </div>
        </UForm>
      </li>
    </ul>
    <UFormField
      name="variables"
      :error-pattern="/^variables$/"
    />
  </div>
</template>
