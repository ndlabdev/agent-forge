<script setup lang="ts">
import type { JsonSchema } from '~/types/agent'
import { useAgentQuery, useUpdateAgentMutation } from '~/queries/useAgents'
import { getErrorMessage } from '~/utils/error'

const props = defineProps<{ agentId: string }>()

const toast = useToast()
const { data: agentData } = useAgentQuery(() => props.agentId)
const updateAgent = useUpdateAgentMutation(() => props.agentId)
const agent = computed(() => agentData.value?.data)

const TEMPLATES: { label: string, schema: JsonSchema }[] = [
  {
    label: 'Classification',
    schema: {
      type: 'object',
      properties: {
        category: { type: 'string', enum: ['billing', 'technical', 'sales', 'other'], description: 'Best matching category' },
        confidence: { type: 'number', minimum: 0, maximum: 1 },
        reason: { type: 'string', description: 'One sentence explaining the choice' }
      },
      required: ['category', 'confidence']
    }
  },
  {
    label: 'Contact extraction',
    schema: {
      type: 'object',
      properties: {
        name: { type: 'string' },
        email: { type: ['string', 'null'], format: 'email' },
        phone: { type: ['string', 'null'] },
        company: { type: ['string', 'null'] }
      },
      required: ['name', 'email', 'phone', 'company']
    }
  },
  {
    label: 'Summary',
    schema: {
      type: 'object',
      properties: {
        title: { type: 'string' },
        summary: { type: 'string', maxLength: 1000 },
        key_points: { type: 'array', items: { type: 'string' }, maxItems: 5 },
        sentiment: { type: 'string', enum: ['positive', 'neutral', 'negative'] }
      },
      required: ['title', 'summary', 'key_points']
    }
  }
]

const enabled = ref(false)
const text = ref('')

watch(() => agent.value?.output_schema, (schema) => {
  enabled.value = !!schema
  text.value = schema ? JSON.stringify(schema, null, 2) : ''
}, { immediate: true })

const parsed = computed<{ schema?: JsonSchema, error?: string }>(() => {
  if (!text.value.trim()) return { error: 'Enter a JSON Schema or pick a template.' }
  try {
    const value = JSON.parse(text.value)
    if (!value || typeof value !== 'object' || Array.isArray(value)) return { error: 'The schema must be a JSON object.' }
    return { schema: value as JsonSchema }
  } catch (err) {
    return { error: `Invalid JSON: ${(err as Error).message}` }
  }
})

interface FieldRow { name: string, type: string, required: boolean, description?: string }
const fields = computed<FieldRow[]>(() => {
  const s = parsed.value.schema
  const props = (s?.properties ?? {}) as Record<string, Record<string, unknown>>
  const required = new Set((s?.required as string[] | undefined) ?? [])
  return Object.entries(props).map(([name, sub]) => {
    const t = sub.type
    let type = Array.isArray(t) ? t.join(' | ') : String(t ?? (sub.enum ? 'enum' : 'any'))
    if (sub.enum) type = `${type}: ${(sub.enum as unknown[]).map(v => JSON.stringify(v)).join(', ')}`
    return { name, type, required: required.has(name), description: sub.description as string | undefined }
  })
})

function applyTemplate(schema: JsonSchema) {
  text.value = JSON.stringify(schema, null, 2)
}

const templateItems = computed(() => [TEMPLATES.map(t => ({ label: t.label, onSelect: () => applyTemplate(t.schema) }))])

async function onSave() {
  if (enabled.value && !parsed.value.schema) return
  try {
    await updateAgent.mutateAsync({ output_schema: enabled.value ? parsed.value.schema! : null })
    toast.add({ title: enabled.value ? 'Output schema saved' : 'Structured output turned off', color: 'success' })
  } catch (err: unknown) {
    toast.add({ title: 'Failed to save', description: getErrorMessage(err), color: 'error' })
  }
}

const dirty = computed(() => {
  const saved = agent.value?.output_schema ?? null
  if (!enabled.value) return saved !== null
  return !parsed.value.schema || JSON.stringify(parsed.value.schema) !== JSON.stringify(saved)
})
</script>

<template>
  <div class="rounded-xl border border-default bg-default p-5 sm:p-6 space-y-5">
    <div class="flex items-center gap-3">
      <div class="flex items-center justify-center size-10 shrink-0 rounded-xl bg-sky-100 dark:bg-sky-900/30">
        <UIcon
          name="i-lucide-braces"
          class="size-5 text-sky-600 dark:text-sky-400"
        />
      </div>
      <div class="min-w-0">
        <p class="text-sm font-semibold">
          Structured Output
        </p>
        <p class="text-xs text-muted mt-0.5">
          Make every answer a JSON object that matches a schema — for APIs, webhooks, multi-step agents and integrations.
        </p>
      </div>
    </div>

    <div class="flex items-center gap-3">
      <USwitch
        v-model="enabled"
        aria-label="Structured output"
        data-testid="output-schema-toggle"
      />
      <span class="text-sm">{{ enabled ? 'Enabled' : 'Disabled' }}</span>
    </div>

    <template v-if="enabled">
      <div class="flex flex-wrap items-center justify-between gap-2">
        <p class="text-xs font-semibold">
          JSON Schema
        </p>
        <UDropdownMenu :items="templateItems">
          <UButton
            label="Start from a template"
            icon="i-lucide-layout-template"
            size="xs"
            variant="outline"
            color="neutral"
          />
        </UDropdownMenu>
      </div>

      <UTextarea
        v-model="text"
        :rows="12"
        autoresize
        :maxrows="24"
        class="w-full font-mono"
        :ui="{ base: 'font-mono text-xs' }"
        placeholder="{&quot;type&quot;: &quot;object&quot;, &quot;properties&quot;: {...}, &quot;required&quot;: [...]}"
        data-testid="output-schema-input"
      />

      <p
        v-if="parsed.error"
        class="text-xs text-error"
      >
        {{ parsed.error }}
      </p>

      <div
        v-else-if="fields.length"
        class="rounded-lg border border-default divide-y divide-default text-xs"
      >
        <div
          v-for="f in fields"
          :key="f.name"
          class="flex flex-wrap items-baseline gap-x-2 gap-y-0.5 px-3 py-2"
        >
          <code class="font-semibold wrap-anywhere">{{ f.name }}</code>
          <span class="text-muted wrap-anywhere">{{ f.type }}</span>
          <UBadge
            v-if="f.required"
            label="required"
            size="sm"
            color="neutral"
            variant="subtle"
          />
          <span
            v-if="f.description"
            class="basis-full text-muted wrap-anywhere"
          >{{ f.description }}</span>
        </div>
      </div>

      <div class="text-xs text-muted space-y-1">
        <p>
          The top level must be an object. Supported: <code>type</code>, <code>properties</code>, <code>required</code>,
          <code>items</code>, <code>enum</code>, <code>anyOf</code>, <code>format</code> (date, date-time, email, uri, uuid),
          min/max values, lengths and item counts. Not supported: <code>$ref</code> and regular expressions.
        </p>
        <p>
          Answers are checked against the schema; the agent gets up to 2 tries to fix a wrong answer, then the run fails
          and its credits are refunded. Deep research runs return a report and aren't affected.
        </p>
      </div>
    </template>

    <div class="flex justify-end">
      <UButton
        label="Save output settings"
        icon="i-lucide-check"
        size="sm"
        :disabled="!dirty || (enabled && !parsed.schema)"
        :loading="updateAgent.isPending.value"
        data-testid="output-schema-save"
        @click="onSave"
      />
    </div>
  </div>
</template>
