<script setup lang="ts">
import type { McpServerDetailOut, McpServerCreate, McpServerUpdate } from '~/types/mcp-server'
import { mcpServerSchema, type McpServerForm } from '~/validations/mcp-server'

const props = defineProps<{
  initial?: Partial<McpServerDetailOut>
  loading?: boolean
  isEdit?: boolean
}>()

const emit = defineEmits<{
  submit: [data: McpServerCreate | McpServerUpdate]
}>()

// Only the organization's owner and admins give it MCP servers (backend core/org_scope).
const { org, isManager } = useOrgRole()

// Found out on the first connection; the others are for a server that needs telling.
const transportOptions = [
  { label: 'Automatic (recommended)', value: 'auto' },
  { label: 'Streamable HTTP', value: 'streamable_http' },
  { label: 'SSE (legacy)', value: 'sse' }
]

const authTypes = [
  { label: 'None', value: 'none' },
  { label: 'Bearer Token', value: 'bearer' },
  { label: 'API Key', value: 'api_key' },
  { label: 'Basic Auth', value: 'basic' }
]

const initialAuthType = props.initial?.auth_type ?? 'none'

const form = reactive<McpServerForm>({
  name: props.initial?.name ?? '',
  url: props.initial?.url ?? 'https://',
  transport: props.initial?.transport ?? 'auto',
  auth_type: initialAuthType ?? 'none',
  auth_token: '',
  auth_header_name: 'X-API-Key',
  auth_key: '',
  auth_username: '',
  auth_password: '',
  // Header values are secret and never come back: on edit, empty means "unchanged".
  headers_json: props.isEdit ? '' : '{}',
  org_server: false
})

function buildAuthConfig(): Record<string, string> | null {
  if (form.auth_type === 'none' || !form.auth_type) return null
  if (form.auth_type === 'bearer') return { token: form.auth_token }
  if (form.auth_type === 'api_key') return { header_name: form.auth_header_name, key: form.auth_key }
  if (form.auth_type === 'basic') return { username: form.auth_username, password: form.auth_password }
  return null
}

function parseJson(str: string): Record<string, string> {
  try {
    const parsed = JSON.parse(str)
    return typeof parsed === 'object' && parsed !== null ? parsed : {}
  } catch {
    return {}
  }
}

function onSubmit() {
  const headers = parseJson(form.headers_json)
  const authConfig = buildAuthConfig()

  if (props.isEdit) {
    const updateData: McpServerUpdate = {
      name: form.name,
      url: form.url,
      transport: form.transport,
      auth_type: form.auth_type === 'none' ? null : form.auth_type,
      ...(form.headers_json.trim() ? { headers } : {})
    }
    if (authConfig) {
      const hasValue = Object.values(authConfig).some(v => v.length > 0)
      if (hasValue) updateData.auth_config = authConfig
    }
    emit('submit', updateData)
  } else {
    const createData: McpServerCreate = {
      name: form.name,
      url: form.url,
      transport: form.transport,
      auth_type: form.auth_type === 'none' ? null : form.auth_type,
      auth_config: authConfig,
      headers,
      org_server: form.org_server
    }
    emit('submit', createData)
  }
}
</script>

<template>
  <UForm
    :schema="mcpServerSchema"
    :state="form"
    class="space-y-6"
    @submit="onSubmit"
  >
    <!-- Basic Info -->
    <div class="space-y-4">
      <h3 class="text-sm font-semibold text-muted uppercase tracking-wide">
        Server Configuration
      </h3>

      <UFormField
        label="Server Name"
        name="name"
        required
        description="A friendly name to identify this MCP server."
      >
        <UInput
          v-model="form.name"
          placeholder="My MCP Server"
          class="w-full"
        />
      </UFormField>

      <UFormField
        label="Server URL"
        name="url"
        required
        description="The endpoint URL of the MCP server."
      >
        <UInput
          v-model="form.url"
          placeholder="https://mcp.example.com/sse"
          class="w-full"
        />
      </UFormField>

      <UFormField
        label="Transport"
        name="transport"
        required
        description="Automatic finds out what the server speaks (current MCP, older versions, or the legacy SSE transport)."
      >
        <USelect
          v-model="form.transport"
          :items="transportOptions"
          value-key="value"
          label-key="label"
          class="w-full"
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
        <div class="grid grid-cols-1 sm:grid-cols-2 gap-4">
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

    <!-- Custom Headers -->
    <div class="space-y-4">
      <h3 class="text-sm font-semibold text-muted uppercase tracking-wide">
        Custom Headers
      </h3>

      <UFormField
        label="Headers (JSON)"
        name="headers_json"
        :description="isEdit && initial?.header_names?.length
          ? `Set: ${initial.header_names.join(', ')} — values are hidden. Leave empty to keep them; enter JSON to replace them all.`
          : 'Additional headers sent with every request to the MCP server. Stored encrypted.'"
      >
        <UTextarea
          v-model="form.headers_json"
          :rows="3"
          class="w-full text-xs"
          :placeholder="isEdit ? '(unchanged)' : '{&quot;X-Custom-Header&quot;: &quot;value&quot;}'"
        />
      </UFormField>
    </div>

    <!-- Org toggle -->
    <UFormField
      v-if="isManager && !isEdit"
      label="Who uses it"
      name="org_server"
      :description="form.org_server
        ? `${org?.name}'s agents use it — not your personal ones. Its owner and admins manage it.`
        : 'Your agents use it. Nobody else sees it.'"
    >
      <div class="flex items-center gap-3">
        <USwitch v-model="form.org_server" />
        <span class="text-sm">{{ form.org_server ? org?.name : 'Yours' }}</span>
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
        {{ isEdit ? 'Save Changes' : 'Add Server' }}
      </UButton>
    </div>
  </UForm>
</template>
