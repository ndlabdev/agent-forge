<script setup lang="ts">
import type { McpAuthState } from '~/utils/mcp'

/** How it signs in: none, a bearer token, an API key header, or Basic.
 * Saved encrypted; a saved value never comes back (``saved``: leave a field
 * empty to keep it). Signing in with OAuth comes later (MC3). */
const auth = defineModel<McpAuthState>({ required: true })
defineProps<{ saved?: boolean }>()

const TYPES = [
  { label: 'No sign-in', value: 'none' },
  { label: 'Bearer token', value: 'bearer' },
  { label: 'API key header', value: 'api_key' },
  { label: 'Username and password (Basic)', value: 'basic' }
]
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
    <UFormField
      v-if="auth.type === 'bearer'"
      label="Token"
      name="auth_token"
      :hint="saved ? 'Saved — leave empty to keep it' : undefined"
    >
      <UInput
        v-model="auth.token"
        type="password"
        autocomplete="off"
        :placeholder="saved ? '•••••••• (unchanged)' : 'The token the server gave you'"
        class="w-full"
      />
    </UFormField>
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
      <UFormField
        label="Key"
        name="auth_key"
        :hint="saved ? 'Saved — leave empty to keep it' : undefined"
      >
        <UInput
          v-model="auth.key"
          type="password"
          autocomplete="off"
          :placeholder="saved ? '•••••••• (unchanged)' : 'The key'"
          class="w-full"
        />
      </UFormField>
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
      <UFormField
        label="Password"
        name="auth_password"
        :hint="saved ? 'Saved — leave both empty to keep them' : undefined"
      >
        <UInput
          v-model="auth.password"
          type="password"
          autocomplete="off"
          :placeholder="saved ? '•••••••• (unchanged)' : ''"
          class="w-full"
        />
      </UFormField>
    </div>
  </div>
</template>
