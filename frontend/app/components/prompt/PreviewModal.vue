<script setup lang="ts">
import { useRenderPromptMutation } from '~/queries/usePromptTemplates'
import type { PromptVariable } from '~/types/prompt'

const props = defineProps<{
  templateId: string
  variables: PromptVariable[]
  version?: number
}>()

const open = defineModel<boolean>('open', { required: true })

const formState = reactive<{ values: Record<string, string> }>({ values: {} })
const rendered = ref('')
const error = ref<string | null>(null)
const tokens = ref<number | null>(null)
const usedVersion = ref<number | null>(null)

const render = useRenderPromptMutation()

watch(open, (v) => {
  if (!v) return
  // Seed inputs with each variable's example (a choice: its default) each time it opens.
  formState.values = Object.fromEntries(
    props.variables.map(p => [p.name, p.type === 'choice' ? (p.default ?? '') : (p.example ?? '')])
  )
  rendered.value = ''
  error.value = null
  tokens.value = null
  usedVersion.value = null
})

async function onSubmit() {
  error.value = null
  try {
    const r = await render.mutateAsync({
      id: props.templateId,
      // An empty field uses the variable's default.
      data: { values: Object.fromEntries(Object.entries(formState.values).filter(([, v]) => v !== '')), version: props.version }
    })
    rendered.value = r.data.rendered
    tokens.value = r.data.estimated_tokens
    usedVersion.value = r.data.version
  } catch (e: unknown) {
    const msg = e && typeof e === 'object' && 'data' in e
      ? (e as { data?: { detail?: { message?: string } } }).data?.detail?.message
      : null
    error.value = msg || 'Render failed'
  }
}
</script>

<template>
  <UModal
    v-model:open="open"
    title="Preview prompt"
    :ui="{ content: 'sm:max-w-3xl' }"
  >
    <template #body>
      <UForm
        :state="formState"
        class="space-y-4"
        @submit="onSubmit"
      >
        <div
          v-if="variables.length"
          class="space-y-3"
        >
          <p class="text-sm font-semibold">
            Variables
          </p>
          <UFormField
            v-for="v in variables"
            :key="v.name"
            :name="`values.${v.name}`"
            :required="v.required"
          >
            <template #label>
              <span class="font-mono text-xs">{{ v.name }}</span>
            </template>
            <template
              v-if="v.description"
              #help
            >
              <span class="text-xs">{{ v.description }}</span>
            </template>
            <PromptValueInput
              v-model="formState.values[v.name]"
              :variable="v"
            />
          </UFormField>
        </div>

        <p
          v-else
          class="text-xs text-muted italic"
        >
          No variables declared — content will be rendered as-is.
        </p>

        <UAlert
          v-if="error"
          color="error"
          variant="subtle"
          icon="i-lucide-circle-x"
          :title="error"
        />

        <div
          v-if="rendered"
          class="space-y-1"
        >
          <div class="flex items-center justify-between">
            <p class="text-sm font-semibold">
              Rendered output
            </p>
            <div class="text-xs text-muted">
              v{{ usedVersion }} · ~{{ tokens?.toLocaleString() }} tokens
            </div>
          </div>
          <pre
            class="text-xs font-mono whitespace-pre-wrap wrap-break-word bg-elevated/50 p-3 rounded-lg max-h-96 overflow-y-auto"
          >{{ rendered }}</pre>
        </div>

        <!-- Hidden submit so Enter inside an input triggers render -->
        <button
          type="submit"
          class="hidden"
        />
      </UForm>
    </template>

    <template #footer>
      <div class="flex justify-end gap-2 w-full">
        <UButton
          label="Close"
          variant="ghost"
          color="neutral"
          @click="open = false"
        />
        <UButton
          label="Render"
          icon="i-lucide-play"
          :loading="render.isPending.value"
          @click="onSubmit"
        />
      </div>
    </template>
  </UModal>
</template>
