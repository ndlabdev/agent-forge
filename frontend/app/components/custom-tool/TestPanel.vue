<script setup lang="ts">
import type { CustomToolOut, CustomToolTestResponse } from '~/types/custom-tool'
import { useTestCustomToolMutation } from '~/queries/useCustomTools'

const props = defineProps<{ tool: CustomToolOut }>()

const testMutation = useTestCustomToolMutation(() => props.tool.id)
const testResult = ref<CustomToolTestResponse | null>(null)

// Build dynamic input fields from input_schema
const inputFields = computed(() => {
  const schema = props.tool.input_schema as { properties?: Record<string, { type?: string; description?: string }>; required?: string[] }
  const properties = schema.properties ?? {}
  const required = new Set(schema.required ?? [])
  return Object.entries(properties).map(([name, prop]) => ({
    name,
    type: prop.type ?? 'string',
    description: prop.description ?? '',
    required: required.has(name)
  }))
})

const inputValues = reactive<Record<string, string>>({})

// Initialize from test_payload or empty
watchEffect(() => {
  const payload = props.tool.test_payload ?? {}
  for (const field of inputFields.value) {
    inputValues[field.name] = String(payload[field.name] ?? '')
  }
})

async function runTest() {
  const params: Record<string, unknown> = {}
  for (const field of inputFields.value) {
    if (inputValues[field.name]) {
      params[field.name] = inputValues[field.name]
    }
  }

  try {
    const response = await testMutation.mutateAsync(params)
    testResult.value = response.data
  } catch (err: unknown) {
    testResult.value = {
      status_code: 0,
      headers: {},
      body: '',
      latency_ms: 0,
      is_error: true,
      error_message: getErrorMessage(err, 'Test failed')
    }
  }
}
</script>

<template>
  <div class="space-y-4">
    <h3 class="text-sm font-semibold">
      Test Tool
    </h3>

    <!-- Input fields -->
    <div
      v-if="inputFields.length > 0"
      class="space-y-3"
    >
      <UFormField
        v-for="field in inputFields"
        :key="field.name"
        :label="field.name"
        :description="field.description"
        :required="field.required"
      >
        <UInput
          v-model="inputValues[field.name]"
          :placeholder="field.description || field.name"
          class="w-full"
        />
      </UFormField>
    </div>

    <p
      v-else
      class="text-xs text-muted"
    >
      This tool has no input parameters.
    </p>

    <UButton
      icon="i-lucide-play"
      :loading="testMutation.isPending.value"
      @click="runTest"
    >
      Run Test
    </UButton>

    <!-- Test Result -->
    <div
      v-if="testResult"
      class="mt-4 space-y-3"
    >
      <div class="flex items-center gap-2">
        <UBadge
          :color="testResult.is_error ? 'error' : 'success'"
          variant="subtle"
        >
          {{ testResult.is_error ? 'Error' : `${testResult.status_code}` }}
        </UBadge>
        <span class="text-xs text-muted">{{ testResult.latency_ms }}ms</span>
      </div>

      <div
        v-if="testResult.is_error && testResult.error_message"
        class="p-3 rounded-lg bg-error-50 dark:bg-error-950 text-sm text-error"
      >
        {{ testResult.error_message }}
      </div>

      <div
        v-if="Object.keys(testResult.headers).length > 0"
        class="space-y-1"
      >
        <p class="text-xs font-medium text-muted">
          Response Headers
        </p>
        <pre class="text-xs bg-gray-50 dark:bg-gray-950 p-3 rounded-lg overflow-auto max-h-24">{{ JSON.stringify(testResult.headers, null, 2) }}</pre>
      </div>

      <div v-if="testResult.body">
        <p class="text-xs font-medium text-muted mb-1">
          Response Body
        </p>
        <pre class="text-xs bg-gray-50 dark:bg-gray-950 p-3 rounded-lg overflow-auto max-h-64">{{ testResult.body }}</pre>
      </div>
    </div>
  </div>
</template>
