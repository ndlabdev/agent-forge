---
name: frontend
description: Frontend architecture, Nuxt v4 conventions, API integration, state management, and component patterns for AgentForge. Use when building pages, components, API calls, auth flow, WebSocket integration, or configuring Nuxt.
---

# AgentForge — Frontend (Nuxt v4)

## Stack
- **Nuxt v4** (Vue 3 Composition API + Vite)
- **TypeScript** (strict mode)
- **Nuxt UI v3** (`@nuxt/ui`) — 125+ components powered by Tailwind CSS v4 + Reka UI; components use `U` prefix (`UButton`, `UInput`, `UCard`, `UBadge`, `UModal`, `USelect`, `UTextarea`, `UForm`, `UFormField`, `UTable`, …)
- **Tailwind CSS v4** — included with `@nuxt/ui`; import via CSS directives
- **Pinia** (`@pinia/nuxt`) + `@pinia-plugin-persistedstate/nuxt` (state management)
- **VueUse** (`@vueuse/nuxt`) (composables)
- **bun** (package manager and runtime — use `bun` instead of `npm`)
- **ofetch** (built-in to Nuxt — use via `useApi()` composable, never call `$fetch` directly in components)

## Project Structure
```
frontend/
├── nuxt.config.ts
├── app.vue                    # Root — wraps with <UApp>
└── app/
    ├── assets/css/main.css    # @import "tailwindcss" + @import "@nuxt/ui"
    ├── pages/
    │   ├── index.vue          # Redirect to /dashboard or /login
    │   ├── login.vue
    │   ├── register.vue
    │   └── dashboard/
    │       ├── index.vue      # Dashboard home
    │       ├── agents/
    │       │   ├── index.vue  # Agent list
    │       │   ├── new.vue    # Create agent
    │       │   └── [id].vue   # Edit agent
    │       └── runs/
    │           ├── index.vue  # Run history
    │           └── [id].vue   # Run detail + live status
    ├── components/
    │   ├── agent/             # AgentCard, AgentForm, AgentList
    │   ├── run/               # RunCard, RunStatus, RunTimeline, RunLiveStream
    │   └── layout/            # AppSidebar, AppHeader, CreditBadge
    ├── composables/
    │   ├── useApi.ts          # Typed API client (wraps $fetch)
    │   └── useRunStream.ts    # WebSocket composable for run streaming
    ├── stores/
    │   ├── auth.ts            # User, access token, isLoggedIn
    │   └── credits.ts         # Credit balance (refreshed after each run)
    ├── types/
    │   ├── api.ts             # Response types (AgentOut, RunOut, UserOut, ...)
    │   └── events.ts          # WebSocket event types
    ├── layouts/
    │   └── dashboard.vue      # Sidebar + main content layout
    └── middleware/
        └── auth.ts            # Redirect to /login if not authenticated
```

## Nuxt v4 Key Differences
- App directory is `app/` (not root-level `pages/`, `components/`, etc.)
- `useNuxtApp()`, `useRuntimeConfig()`, `useFetch()` work the same as Nuxt 3
- Stricter TypeScript defaults

## nuxt.config.ts
```ts
export default defineNuxtConfig({
  compatibilityDate: '2025-01-01',
  modules: ['@nuxt/ui', '@pinia/nuxt', '@pinia-plugin-persistedstate/nuxt', '@vueuse/nuxt'],
  css: ['~/assets/css/main.css'],
  runtimeConfig: {
    public: {
      apiBase: process.env.NUXT_PUBLIC_API_BASE || 'http://localhost:8000',
    },
  },
})
```

## app/assets/css/main.css
```css
@import "tailwindcss";
@import "@nuxt/ui";
```

## app.vue
```vue
<template>
  <UApp>
    <NuxtLayout>
      <NuxtPage />
    </NuxtLayout>
  </UApp>
</template>
```
`<UApp>` is required for `UToast`, `UTooltip`, and Programmatic Overlays to work.

## API Integration

### Base API composable (`composables/useApi.ts`)
```ts
export function useApi() {
  const config = useRuntimeConfig()
  const auth = useAuthStore()

  const $api = $fetch.create({
    baseURL: config.public.apiBase,
    onRequest({ options }) {
      if (auth.accessToken) {
        options.headers = {
          ...options.headers,
          Authorization: `Bearer ${auth.accessToken}`,
        }
      }
    },
    async onResponseError({ response }) {
      if (response.status === 401) {
        await auth.refresh()
      }
    },
  })

  return { $api }
}
```

### API Response Types (`types/api.ts`)
```ts
export interface ApiResponse<T> {
  status: 'success'
  data: T
  meta?: { next_cursor?: string | null }
}

export interface UserOut {
  id: string; email: string; name: string | null
  tier: string; credits: number; is_verified: boolean; created_at: string
}

export interface AgentOut {
  id: string; name: string; description: string | null
  system_prompt: string; model_preference: string
  tools: string[]; max_steps: number; max_budget: number
  is_public: boolean; total_runs: number; success_rate: number
  created_at: string; updated_at: string
}

export interface RunOut {
  id: string; agent_id: string; status: string
  task: string; result: string | null; error_message: string | null
  steps: object[] | null; total_tokens: number | null
  total_cost: number | null; credits_used: number | null
  model_used: string | null; duration_ms: number | null
  created_at: string; completed_at: string | null
}
```

### WebSocket Event Types (`types/events.ts`)
```ts
export type RunEventType = 'status_change' | 'step_start' | 'tool_call' | 'tool_result' | 'done'
export interface RunEvent {
  event: RunEventType
  data: Record<string, unknown>
}
```

## Auth Store (`stores/auth.ts`)
```ts
export const useAuthStore = defineStore('auth', () => {
  const accessToken = ref<string | null>(null)
  const user = ref<UserOut | null>(null)
  const isLoggedIn = computed(() => !!accessToken.value)

  async function login(email: string, password: string) { ... }
  async function register(email: string, password: string, name?: string) { ... }
  async function refresh() { ... }   // POST /auth/refresh (cookie-based)
  async function fetchMe() { ... }   // GET /users/me
  function logout() { accessToken.value = null; user.value = null; navigateTo('/login') }

  return { accessToken, user, isLoggedIn, login, register, refresh, fetchMe, logout }
})
// accessToken NOT persisted — Pinia memory only (XSS-safe)
```

**Token storage rule:** Access token in Pinia memory only (NOT localStorage — XSS risk).
Refresh token is HttpOnly cookie (handled by browser automatically).

## WebSocket Composable (`composables/useRunStream.ts`)
```ts
export function useRunStream(runId: string) {
  const auth = useAuthStore()
  const config = useRuntimeConfig()
  const events = ref<RunEvent[]>([])
  const isDone = ref(false)

  const wsBase = config.public.apiBase.replace(/^http/, 'ws')
  let ws: WebSocket | null = null

  function connect() {
    ws = new WebSocket(`${wsBase}/api/v1/runs/${runId}/ws?token=${auth.accessToken}`)
    ws.onmessage = (e) => {
      const event: RunEvent = JSON.parse(e.data)
      events.value.push(event)
      if (event.event === 'done') isDone.value = true
    }
    ws.onerror = () => { isDone.value = true }
  }

  onMounted(connect)
  onUnmounted(() => ws?.close())

  return { events, isDone }
}
```

## Auth Middleware (`middleware/auth.ts`)
```ts
export default defineNuxtRouteMiddleware((to) => {
  const auth = useAuthStore()
  if (!auth.isLoggedIn && to.path.startsWith('/dashboard')) {
    return navigateTo('/login')
  }
})
```
Apply to dashboard pages: `definePageMeta({ middleware: 'auth' })`

## Environment Variables (`.env`)
```
NUXT_PUBLIC_API_BASE=http://localhost:8000
```
Production: `NUXT_PUBLIC_API_BASE=https://api.agentforge.io`

## Development
```bash
cd frontend
bun install
bun run dev      # http://localhost:3000
```

## Code Rules for Frontend
- Use `<script setup lang="ts">` on all components (no Options API)
- Use `definePageMeta()` for page-level config (middleware, layout, title)
- Prefer composables over components for reusable logic
- Never store access token in `localStorage` — Pinia memory only
- All API calls go through `useApi()` composable — never call `$fetch` directly in components
- Loading states: use `useAsyncData` or `useFetch` for server-side data, handle `pending` + `error`
- Use `UToast` (via `useToast()`) for user-facing feedback (success, error messages)
- Error boundaries: wrap route-level errors in `NuxtErrorBoundary`
- Use `bun` for all package operations: `bun install`, `bun add <pkg>`, `bun run dev`
