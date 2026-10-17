<script setup lang="ts">
import type { CustomToolOut, InputParameter, CustomToolCreate, CustomToolUpdate } from '~/types/custom-tool'
import { customToolSchema, type CustomToolForm } from '~/validations/custom-tool'

const props = defineProps<{
  initial?: Partial<CustomToolOut>
  loading?: boolean
  isEdit?: boolean
}>()

const emit = defineEmits<{
  submit: [data: CustomToolCreate | CustomToolUpdate]
}>()

// Only the organization's owner and admins give it tools (backend core/org_scope).
const { org, isManager } = useOrgRole()

const httpMethods = [
  { label: 'GET', value: 'GET' },
  { label: 'POST', value: 'POST' },
  { label: 'PUT', value: 'PUT' },
  { label: 'PATCH', value: 'PATCH' },
  { label: 'DELETE', value: 'DELETE' }
]

const authTypes = [
  { label: 'None', value: 'none' },
  { label: 'Bearer Token', value: 'bearer' },
  { label: 'API Key', value: 'api_key' },
  { label: 'Basic Auth', value: 'basic' }
]

// Parse initial auth_config for edit mode (only has_auth flag is visible)
const initialAuthType = props.initial?.auth_type ?? 'none'

const form = reactive<CustomToolForm>({
  name: props.initial?.name ?? '',
  display_name: props.initial?.display_name ?? '',
  description: props.initial?.description ?? '',
  http_method: props.initial?.http_method ?? 'GET',
  url_template: props.initial?.url_template ?? 'https://',
  headers_json: props.initial?.headers_template ? JSON.stringify(props.initial.headers_template, null, 2) : '{}',
  body_json: props.initial?.body_template ? JSON.stringify(props.initial.body_template, null, 2) : '{}',
  query_params_json: props.initial?.query_params_template ? JSON.stringify(props.initial.query_params_template, null, 2) : '{}',
  auth_type: initialAuthType ?? 'none',
  auth_token: '',
  auth_header_name: 'X-API-Key',
  auth_key: '',
  auth_username: '',
  auth_password: '',
  timeout_seconds: props.initial?.timeout_seconds ?? 15,
  org_tool: false
})

// Input parameters management
const parameters = ref<InputParameter[]>([])

// Initialize parameters from input_schema
if (props.initial?.input_schema) {
  const schema = props.initial.input_schema as {
    properties?: Record<string, { type?: string, description?: string }>
    required?: string[]
  }
  const required = new Set(schema.required ?? [])
  parameters.value = Object.entries(schema.properties ?? {}).map(([name, prop]) => ({
    name,
    type: (prop.type as string) ?? 'string',
    description: (prop.description as string) ?? '',
    required: required.has(name)
  }))
}

function addParameter() {
  parameters.value.push({ name: '', type: 'string', description: '', required: false })
}

function removeParameter(index: number) {
  parameters.value.splice(index, 1)
}

const paramTypes = [
  { label: 'String', value: 'string' },
  { label: 'Number', value: 'number' },
  { label: 'Boolean', value: 'boolean' },
  { label: 'Integer', value: 'integer' }
]

function buildInputSchema(): Record<string, unknown> {
  const properties: Record<string, unknown> = {}
  const required: string[] = []

  for (const param of parameters.value) {
    if (!param.name.trim()) continue
    properties[param.name] = {
      type: param.type,
      description: param.description
    }
    if (param.required) {
      required.push(param.name)
    }
  }

  return { type: 'object', properties, required }
}

function buildAuthConfig(): Record<string, string> | null {
  if (form.auth_type === 'none' || !form.auth_type) return null
  if (form.auth_type === 'bearer') return { token: form.auth_token }
  if (form.auth_type === 'api_key') return { header_name: form.auth_header_name, key: form.auth_key }
  if (form.auth_type === 'basic') return { username: form.auth_username, password: form.auth_password }
  return null
}

function parseJson(str: string): Record<string, unknown> | null {
  try {
    const parsed = JSON.parse(str)
    return typeof parsed === 'object' && parsed !== null ? parsed : null
  } catch {
    return null
  }
}

function onSubmit() {
  const headers = parseJson(form.headers_json) ?? {}
  const body = form.body_json.trim() === '{}' ? null : parseJson(form.body_json)
  const queryParams = form.query_params_json.trim() === '{}' ? null : parseJson(form.query_params_json)
  const authConfig = buildAuthConfig()

  if (props.isEdit) {
    const updateData: CustomToolUpdate = {
      display_name: form.display_name,
      description: form.description,
      http_method: form.http_method,
      url_template: form.url_template,
      headers_template: headers as Record<string, string>,
      body_template: body,
      query_params_template: queryParams as Record<string, string> | null,
      auth_type: form.auth_type === 'none' ? null : form.auth_type,
      timeout_seconds: form.timeout_seconds,
      input_schema: buildInputSchema()
    }
    // Only include auth_config if user entered new values
    if (authConfig) {
      const hasValue = Object.values(authConfig).some(v => v.length > 0)
      if (hasValue) updateData.auth_config = authConfig
    }
    emit('submit', updateData)
  } else {
    const createData: CustomToolCreate = {
      name: form.name,
      display_name: form.display_name,
      description: form.description,
      http_method: form.http_method,
      url_template: form.url_template,
      headers_template: headers as Record<string, string>,
      body_template: body,
      query_params_template: queryParams as Record<string, string> | null,
      auth_type: form.auth_type === 'none' ? null : form.auth_type,
      auth_config: authConfig,
      timeout_seconds: form.timeout_seconds,
      input_schema: buildInputSchema(),
      test_payload: null,
      org_tool: form.org_tool
    }
    emit('submit', createData)
  }
}

// Secret picker
const showSecretPicker = ref(false)
const secretTargetField = ref<string>('')

function openSecretPicker(field: string) {
  secretTargetField.value = field
  showSecretPicker.value = true
}

function insertSecret(name: string) {
  const placeholder = `{{${name}}}`
  const field = secretTargetField.value as keyof typeof form
  if (field && typeof form[field] === 'string') {
    (form as Record<string, unknown>)[field] = form[field] + placeholder
  }
}

// Detect referenced secrets across all template fields
const referencedSecrets = computed(() => {
  const re = /\{\{([A-Z_][A-Z0-9_]*)\}\}/g
  const names = new Set<string>()
  for (const val of [form.url_template, form.headers_json, form.body_json, form.query_params_json]) {
    if (!val) continue
    for (const match of val.matchAll(re)) {
      if (match[1]) names.add(match[1])
    }
  }
  return [...names]
})
</script>

<template>
  <UForm
    :schema="customToolSchema"
    :state="form"
    class="space-y-6"
    @submit="onSubmit"
  >
    <!-- Basic Info -->
    <div class="space-y-4">
      <h3 class="text-sm font-semibold text-muted uppercase tracking-wide">
        Basic Info
      </h3>

      <UFormField
        v-if="!isEdit"
        label="Tool Name"
        name="name"
        required
        description="Unique identifier (lowercase, underscores). Used by agents to reference this tool."
      >
        <UInput
          v-model="form.name"
          placeholder="my_api_tool"
          class="w-full"
        />
      </UFormField>

      <UFormField
        label="Display Name"
        name="display_name"
        required
      >
        <UInput
          v-model="form.display_name"
          placeholder="My API Tool"
          class="w-full"
        />
      </UFormField>

      <UFormField
        label="Description"
        name="description"
        required
        description="Describe what this tool does. This is shown to the AI agent."
      >
        <UTextarea
          v-model="form.description"
          placeholder="Fetches user data from the internal CRM API..."
          :rows="3"
          class="w-full"
        />
      </UFormField>
    </div>

    <!-- HTTP Configuration -->
    <div class="space-y-4">
      <h3 class="text-sm font-semibold text-muted uppercase tracking-wide">
        HTTP Configuration
      </h3>

      <div class="grid grid-cols-3 gap-4">
        <UFormField
          label="Method"
          name="http_method"
          required
        >
          <USelect
            v-model="form.http_method"
            :items="httpMethods"
            value-key="value"
            label-key="label"
            class="w-full"
          />
        </UFormField>
        <UFormField
          label="URL Template"
          name="url_template"
          required
          class="col-span-2"
        >
          <div class="flex gap-1.5">
            <UInput
              v-model="form.url_template"
              placeholder="https://api.example.com/endpoint/{{id}}"
              class="w-full flex-1"
            />
            <UButton
              icon="i-lucide-lock-keyhole"
              size="xs"
              variant="ghost"
              color="neutral"
              title="Insert secret"
              @click="openSecretPicker('url_template')"
            />
          </div>
        </UFormField>
      </div>

      <!-- Referenced secrets banner -->
      <div
        v-if="referencedSecrets.length"
        class="rounded-lg bg-violet-50 dark:bg-violet-950/20 border border-violet-200 dark:border-violet-800 px-3 py-2 flex items-center gap-2 flex-wrap"
      >
        <UIcon
          name="i-lucide-lock-keyhole"
          class="size-3.5 text-violet-500 shrink-0"
        />
        <span class="text-xs text-violet-700 dark:text-violet-300">Secrets used:</span>
        <UBadge
          v-for="name in referencedSecrets"
          :key="name"
          color="secondary"
          variant="subtle"
          size="xs"
          class="font-mono"
        >
          {{ name }}
        </UBadge>
      </div>

      <UFormField
        label="Headers (JSON)"
        name="headers_json"
      >
        <div class="flex gap-1.5">
          <UTextarea
            v-model="form.headers_json"
            :rows="3"
            class="w-full text-xs flex-1"
            placeholder="{&quot;Authorization&quot;: &quot;Bearer {{API_TOKEN}}&quot;}"
          />
          <UButton
            icon="i-lucide-lock-keyhole"
            size="xs"
            variant="ghost"
            color="neutral"
            class="self-start mt-1"
            title="Insert secret"
            @click="openSecretPicker('headers_json')"
          />
        </div>
      </UFormField>

      <UFormField
        label="Body Template (JSON)"
        name="body_json"
      >
        <div class="flex gap-1.5">
          <UTextarea
            v-model="form.body_json"
            :rows="3"
            class="w-full text-xs flex-1"
            placeholder="{&quot;query&quot;: &quot;{{search_term}}&quot;}"
          />
          <UButton
            icon="i-lucide-lock-keyhole"
            size="xs"
            variant="ghost"
            color="neutral"
            class="self-start mt-1"
            title="Insert secret"
            @click="openSecretPicker('body_json')"
          />
        </div>
      </UFormField>

      <UFormField
        label="Query Parameters (JSON)"
        name="query_params_json"
      >
        <div class="flex gap-1.5">
          <UTextarea
            v-model="form.query_params_json"
            :rows="2"
            class="w-full text-xs flex-1"
            placeholder="{&quot;page&quot;: &quot;{{page}}&quot;, &quot;limit&quot;: &quot;10&quot;}"
          />
          <UButton
            icon="i-lucide-lock-keyhole"
            size="xs"
            variant="ghost"
            color="neutral"
            class="self-start mt-1"
            title="Insert secret"
            @click="openSecretPicker('query_params_json')"
          />
        </div>
      </UFormField>

      <UFormField
        label="Timeout (seconds)"
        name="timeout_seconds"
      >
        <UInput
          v-model.number="form.timeout_seconds"
          type="number"
          :min="1"
          :max="30"
          class="w-36"
        />
      </UFormField>
    </div>

    <!-- Authentication -->
    <div class="space-y-4">
      <h3 class="text-sm font-semibold text-muted uppercase tracking-wide">
        Authentication
      </h3>

      <UFormField
        label="Auth Type"
        name="auth_type"
      >
        <USelect
          v-model="form.auth_type"
          :items="authTypes"
          value-key="value"
          label-key="label"
          class="w-full"
        />
      </UFormField>

      <!-- Bearer Token -->
      <UFormField
        v-if="form.auth_type === 'bearer'"
        label="Bearer Token"
        name="auth_token"
      >
        <UInput
          v-model="form.auth_token"
          type="password"
          :placeholder="isEdit ? '(unchanged — enter new value to update)' : 'Enter bearer token'"
          class="w-full"
        />
      </UFormField>

      <!-- API Key -->
      <template v-if="form.auth_type === 'api_key'">
        <UFormField
          label="Header Name"
          name="auth_header_name"
        >
          <UInput
            v-model="form.auth_header_name"
            placeholder="X-API-Key"
            class="w-full"
          />
        </UFormField>
        <UFormField
          label="API Key"
          name="auth_key"
        >
          <UInput
            v-model="form.auth_key"
            type="password"
            :placeholder="isEdit ? '(unchanged — enter new value to update)' : 'Enter API key'"
            class="w-full"
          />
        </UFormField>
      </template>

      <!-- Basic Auth -->
      <template v-if="form.auth_type === 'basic'">
        <div class="grid grid-cols-2 gap-4">
          <UFormField
            label="Username"
            name="auth_username"
          >
            <UInput
              v-model="form.auth_username"
              placeholder="Username"
              class="w-full"
            />
          </UFormField>
          <UFormField
            label="Password"
            name="auth_password"
          >
            <UInput
              v-model="form.auth_password"
              type="password"
              :placeholder="isEdit ? '(unchanged)' : 'Password'"
              class="w-full"
            />
          </UFormField>
        </div>
      </template>
    </div>

    <!-- Input Parameters -->
    <div class="space-y-4">
      <div class="flex items-center justify-between">
        <h3 class="text-sm font-semibold text-muted uppercase tracking-wide">
          Input Parameters
        </h3>
        <UButton
          icon="i-lucide-plus"
          size="xs"
          color="neutral"
          variant="outline"
          @click="addParameter"
        >
          Add Parameter
        </UButton>
      </div>

      <p class="text-xs text-muted">
        Define the parameters the AI agent can pass to this tool. Reference them in URL, headers, and body using <code v-pre>{{param_name}}</code> syntax.
      </p>

      <div
        v-for="(param, index) in parameters"
        :key="index"
        class="flex items-start gap-3 p-3 rounded-lg border border-gray-200 dark:border-gray-800"
      >
        <div class="flex-1 grid grid-cols-2 gap-3">
          <UInput
            v-model="param.name"
            placeholder="Parameter name"
            class=""
          />
          <USelect
            v-model="param.type"
            :items="paramTypes"
            value-key="value"
            label-key="label"
          />
          <UInput
            v-model="param.description"
            placeholder="Description (shown to AI)"
            class="col-span-2"
          />
          <div class="flex items-center gap-2 col-span-2">
            <USwitch v-model="param.required" />
            <span class="text-xs text-muted">Required</span>
          </div>
        </div>
        <UButton
          icon="i-lucide-x"
          size="xs"
          color="error"
          variant="ghost"
          @click="removeParameter(index)"
        />
      </div>

      <div
        v-if="parameters.length === 0"
        class="text-xs text-muted text-center py-4 border border-dashed border-gray-300 dark:border-gray-700 rounded-lg"
      >
        No parameters defined. Click "Add Parameter" to get started.
      </div>
    </div>

    <!-- Org tool toggle -->
    <UFormField
      v-if="isManager && !isEdit"
      label="Who uses it"
      name="org_tool"
      :description="form.org_tool
        ? `${org?.name}'s agents use it — not your personal ones. Its owner and admins manage it.`
        : 'Your agents use it. Nobody else sees it.'"
    >
      <div class="flex items-center gap-3">
        <USwitch v-model="form.org_tool" />
        <span class="text-sm">{{ form.org_tool ? org?.name : 'Yours' }}</span>
      </div>
    </UFormField>

    <!-- Actions -->
    <div class="flex justify-end gap-3 pt-2">
      <UButton
        color="neutral"
        variant="outline"
        @click="$router.back()"
      >
        Cancel
      </UButton>
      <UButton
        type="submit"
        :loading="loading"
      >
        {{ isEdit ? 'Save Changes' : 'Create Tool' }}
      </UButton>
    </div>
    <!-- Secret Picker Modal -->
    <CustomToolSecretPicker
      :open="showSecretPicker"
      :target-field="secretTargetField"
      :scope="(initial?.org_id || form.org_tool) ? 'org' : 'personal'"
      @close="showSecretPicker = false"
      @select="insertSecret"
    />
  </UForm>
</template>
