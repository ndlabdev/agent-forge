<script setup lang="ts">
import * as v from 'valibot'
import type { FormSubmitEvent } from '#ui/types'
import type { CustomToolOut, CustomToolTestResponse, InputSchemaDefinition } from '~/types/custom-tool'
import { useTestCustomToolMutation } from '~/queries/useCustomTools'

const props = defineProps<{ tool: CustomToolOut }>()

const testMutation = useTestCustomToolMutation(() => props.tool.id)
const testResult = ref<CustomToolTestResponse | null>(null)

// Build dynamic input fields from input_schema
const inputFields = computed(() => {
  const schema = props.tool.input_schema as InputSchemaDefinition
  const properties = schema.properties ?? {}
  const required = new Set(schema.required ?? [])
  return Object.entries(properties).map(([name, prop]) => ({
    name,
    type: prop.type ?? 'string',
    description: prop.description ?? '',
    required: required.has(name)
  }))
})

// Build dynamic Valibot schema from input_schema
const validationSchema = computed(() => {
  const shape: Record<string, v.GenericSchema> = {}
  for (const field of inputFields.value) {
    shape[field.name] = field.required
      ? v.pipe(v.string(), v.nonEmpty(`${field.name} is required`))
      : v.string()
  }
  return v.object(shape)
})

const inputValues = reactive<Record<string, string>>({})

// Initialize from test_payload — only re-run when tool changes
watch(() => [props.tool.id, props.tool.test_payload] as const, ([, payload]) => {
  const data = (payload ?? {}) as Record<string, unknown>
  for (const field of inputFields.value) {
    inputValues[field.name] = String(data[field.name] ?? '')
  }
}, { immediate: true })

function errorResult(err: unknown): CustomToolTestResponse {
  return {
    status_code: 0,
    headers: {},
    body: '',
    latency_ms: 0,
    is_error: true,
    error_message: getErrorMessage(err, 'Test failed')
  }
}

async function onSubmit(event: FormSubmitEvent<{ [x: string]: unknown }>) {
  const params: Record<string, unknown> = {}
  for (const field of inputFields.value) {
    const val = event.data[field.name]
    if (val) params[field.name] = val
  }

  try {
    const response = await testMutation.mutateAsync(params)
    testResult.value = response.data
  } catch (err: unknown) {
    testResult.value = errorResult(err)
  }
}

async function runTestNoParams() {
  try {
    const response = await testMutation.mutateAsync({})
    testResult.value = response.data
  } catch (err: unknown) {
    testResult.value = errorResult(err)
  }
}
</script>

<template>
  <div class="space-y-4">
    <h3 class="text-sm font-semibold">
      Test Tool
    </h3>

    <!-- Input fields -->
    <UForm
      v-if="inputFields.length > 0"
      :schema="validationSchema"
      :state="inputValues"
      class="space-y-3"
      @submit="onSubmit"
    >
      <UFormField
        v-for="field in inputFields"
        :key="field.name"
        :label="field.name"
        :description="field.description"
        :name="field.name"
        :required="field.required"
      >
        <UInput
          v-model="inputValues[field.name]"
          :placeholder="field.description || field.name"
          class="w-full"
        />
      </UFormField>

      <UButton
        type="submit"
        icon="i-lucide-play"
        :loading="testMutation.isPending.value"
      >
        Run Test
      </UButton>
    </UForm>

    <template v-else>
      <p class="text-xs text-muted">
        This tool has no input parameters.
      </p>
      <UButton
        icon="i-lucide-play"
        :loading="testMutation.isPending.value"
        @click="runTestNoParams"
      >
        Run Test
      </UButton>
    </template>

    <!-- Test Result -->
    <CustomToolTestResult
      v-if="testResult"
      :result="testResult"
    />
  </div>
</template>
