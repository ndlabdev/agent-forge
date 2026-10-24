<script setup lang="ts">
import type { McpAuthState } from '~/utils/mcp'

/** How it signs in: on its own page (OAuth), a bearer token, an API key
 * header, Basic, or not at all. A token, key or password is typed (saved
 * encrypted) or taken from Secrets; a saved value never comes back
 * (``saved``: leave a field empty to keep it). */
const auth = defineModel<McpAuthState>({ required: true })
const props = withDefaults(defineProps<{
  saved?: boolean
  scope: 'personal' | 'org'
  savedSecret?: string | null
  /** Offer signing in on the server's own page (MCP servers; not custom tools). */
  oauth?: boolean
}>(), { oauth: true })

const TYPES = computed(() => [
  { label: 'No sign-in', value: 'none' },
  ...(props.oauth ? [{ label: 'Sign in on its own page (OAuth)', value: 'oauth' }] : []),
  { label: 'Bearer token', value: 'bearer' },
  { label: 'API key header', value: 'api_key' },
  { label: 'Username and password (Basic)', value: 'basic' }
])
</script>

<template>
  <div class="space-y-3">
    <UFormField
      label="Sign-in"
      name="auth_type"
    >
      <USelect
        v-model="auth.type"
        :items="TYPES"
        class="w-full sm:w-72"
      />
    </UFormField>
    <p
      v-if="auth.type === 'oauth'"
      class="text-sm text-toned"
    >
      You'll be sent to the server's own sign-in page; its agents then act as the account you sign in with.
    </p>
    <McpServerSecretInput
      v-else-if="auth.type === 'bearer'"
      v-model="auth.token"
      label="Token"
      :scope="scope"
      :saved="saved"
      :saved-secret="savedSecret"
      placeholder="The token the server gave you"
    />
    <div
      v-else-if="auth.type === 'api_key'"
      class="grid grid-cols-1 sm:grid-cols-[12rem_1fr] gap-3"
    >
      <UFormField
        label="Header"
        name="auth_header_name"
      >
        <UInput
          v-model="auth.header_name"
          placeholder="X-API-Key"
          class="w-full"
        />
      </UFormField>
      <McpServerSecretInput
        v-model="auth.key"
        label="Key"
        :scope="scope"
        :saved="saved"
        :saved-secret="savedSecret"
        placeholder="The key"
      />
    </div>
    <div
      v-else-if="auth.type === 'basic'"
      class="grid grid-cols-1 sm:grid-cols-2 gap-3"
    >
      <UFormField
        label="Username"
        name="auth_username"
      >
        <UInput
          v-model="auth.username"
          autocomplete="off"
          :placeholder="saved ? '(unchanged)' : ''"
          class="w-full"
        />
      </UFormField>
      <McpServerSecretInput
        v-model="auth.password"
        label="Password"
        :scope="scope"
        :saved="saved"
        :saved-secret="savedSecret"
      />
    </div>
  </div>
</template>
