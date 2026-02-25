---
name: frontend
description: Frontend architecture, component patterns, API integration, and UI guidelines for AgentForge using Nuxt 4, Nuxt UI v4, and TanStack Query. Use when building pages, components, layouts, forms, API calls, state management, or any frontend work.
---

# AgentForge — Frontend

## Tech Stack
- Framework: Nuxt 4 (Vue 3 Composition API + TypeScript)
- UI Library: Nuxt UI v4 (125+ components, Tailwind CSS v4, Reka UI)
- Data Fetching: TanStack Query via @peterbud/nuxt-query
- Validation: Valibot (lightweight, tree-shakeable)
- Icons: Nuxt Icon (@nuxt/icon)

## Nuxt Auto-Import Rules

### Components
Nuxt auto-imports components based on folder path + filename.
`components/agent/Card.vue` → auto-imported as `<AgentCard />`
`components/run/StatusBadge.vue` → auto-imported as `<RunStatusBadge />`

**CRITICAL: Do NOT prefix filename with folder name.**
```
WRONG:  components/agent/AgentCard.vue    → becomes <AgentAgentCard />
RIGHT:  components/agent/Card.vue         → becomes <AgentCard />
```

**pathPrefix disabled alternative:**
If `pathPrefix: false` in nuxt.config.ts, folder names are ignored:
`components/agent/AgentCard.vue` → `<AgentCard />`
Choose one strategy and stick with it.

### Composables
Nuxt auto-imports from `composables/` (top-level files only).
`composables/useAuth.ts` → `useAuth()` available everywhere
`composables/useApi.ts` → `useApi()` available everywhere

**Nested folders are NOT auto-imported by default.**
```
composables/
├── useAuth.ts          ✅ auto-imported
├── useApi.ts           ✅ auto-imported
├── index.ts            ✅ auto-imported (re-exports)
└── nested/
    └── useHelper.ts    ❌ NOT auto-imported
```
For nested: re-export from `composables/index.ts` or configure scanner.

### Utils
Same rules as composables — `utils/` top-level files auto-imported.

### Pages
File-based routing — no manual route config needed.
`pages/index.vue` → `/`
`pages/login.vue` → `/login`
`pages/agents/index.vue` → `/agents`
`pages/agents/[id].vue` → `/agents/:id`

### No manual imports needed for:
- Vue APIs: `ref`, `computed`, `watch`, `onMounted`, etc.
- Nuxt APIs: `useRoute`, `useRouter`, `navigateTo`, `useCookie`, etc.
- Nuxt UI: `useToast`, `useOverlay`, all `<U...>` components
- TanStack Query: `useQuery`, `useMutation`, `useQueryClient` (via nuxt-query autoImports)
- Your own composables and utils (top-level files)

**Do NOT manually import auto-imported items.**
```typescript
// WRONG: unnecessary import
import { ref, computed } from 'vue'
import { useRoute } from 'vue-router'
import { useToast } from '#imports'

// RIGHT: just use them directly
const route = useRoute()
const toast = useToast()
const count = ref(0)
```

## Project Structure

```
frontend/
├── nuxt.config.ts
├── app.config.ts                # Nuxt UI theme overrides
├── app.vue
├── assets/
│   └── css/
│       └── main.css             # Tailwind + Nuxt UI imports
├── components/
│   ├── common/                  # Shared across domains
│   │   ├── EmptyState.vue       → <CommonEmptyState />
│   │   ├── ConfirmDialog.vue    → <CommonConfirmDialog />
│   │   └── PageHeader.vue       → <CommonPageHeader />
│   ├── agent/                   # Agent domain
│   │   ├── Card.vue             → <AgentCard />
│   │   ├── Form.vue             → <AgentForm />
│   │   ├── ToolSelector.vue     → <AgentToolSelector />
│   │   └── RunLog.vue           → <AgentRunLog />
│   ├── run/                     # Run domain
│   │   ├── StatusBadge.vue      → <RunStatusBadge />
│   │   ├── StepItem.vue         → <RunStepItem />
│   │   └── Timeline.vue         → <RunTimeline />
│   └── billing/                 # Billing domain
│       ├── CreditBalance.vue    → <BillingCreditBalance />
│       └── PackCard.vue         → <BillingPackCard />
├── composables/                 # Auto-imported
│   ├── useAuth.ts               # Auth state + token management
│   ├── useApi.ts                # Base API client with auth headers
│   └── useWebSocket.ts          # WebSocket for realtime logs
├── layouts/
│   ├── default.vue              # App layout (sidebar + header)
│   └── auth.vue                 # Auth pages (centered)
├── middleware/
│   └── auth.ts                  # Redirect if not logged in
├── pages/
│   ├── index.vue                # Dashboard
│   ├── login.vue
│   ├── register.vue
│   ├── agents/
│   │   ├── index.vue            # Agent list
│   │   ├── new.vue              # Create agent
│   │   └── [id].vue             # Agent detail + run
│   ├── runs/
│   │   ├── index.vue            # Run history
│   │   └── [id].vue             # Run detail
│   ├── billing.vue              # Credits + purchase
│   └── settings.vue             # Profile + API keys
├── queries/                     # TanStack Query definitions
│   ├── keys.ts                  # Centralized query key factory
│   ├── useAgents.ts
│   ├── useRuns.ts
│   └── useCredits.ts
├── types/                       # TypeScript interfaces
│   ├── agent.ts
│   ├── run.ts
│   ├── user.ts
│   └── api.ts
└── utils/                       # Auto-imported helpers
    ├── formatters.ts
    └── constants.ts
```

## Component Rules

### Naming (respecting auto-import)
- Folder = domain prefix (agent/, run/, billing/, common/)
- Filename = what the component IS, no domain prefix
- Result: `<DomainFilename />` auto-generated by Nuxt

### Component Design
- Single Responsibility: one component = one purpose
- Props down, events up
- Under 150 lines — extract if larger
- No business logic in templates — use computed or composables
- TypeScript interfaces for all props and emits

### Component Template
```vue
<script setup lang="ts">
// Only import what Nuxt does NOT auto-import (e.g. local types)
import type { Agent } from '~/types/agent'

// Props & Emits — always typed
interface Props {
  agent: Agent
  isLoading?: boolean
}

interface Emits {
  (e: 'edit', id: string): void
  (e: 'delete', id: string): void
}

const props = withDefaults(defineProps<Props>(), {
  isLoading: false,
})

const emit = defineEmits<Emits>()

// Composables (auto-imported, no import statement)
const toast = useToast()

// State
const isConfirmOpen = ref(false)

// Computed
const statusColor = computed(() =>
  props.agent.is_active ? 'success' : 'neutral'
)

// Methods
function handleDelete() {
  emit('delete', props.agent.id)
  isConfirmOpen.value = false
}
</script>

<template>
  <!-- Use Nuxt UI components -->
</template>
```

### When to Extract Components
- Used 2+ times → extract to components/{domain}/
- Shared across domains → extract to components/common/
- Complex logic → extract to composables/
- Formatting helpers → extract to utils/

## TanStack Query Patterns

### Setup (nuxt.config.ts)
```typescript
export default defineNuxtConfig({
  modules: ['@nuxt/ui', '@peterbud/nuxt-query'],
  nuxtQuery: {
    autoImports: ['useQuery', 'useMutation', 'useQueryClient'],
    queryClientOptions: {
      defaultOptions: {
        queries: {
          staleTime: 60_000,
          retry: 1,
          refetchOnWindowFocus: false,
        },
      },
    },
  },
})
```

### Query Key Factory (queries/keys.ts)
```typescript
export const queryKeys = {
  agents: {
    all: ['agents'] as const,
    detail: (id: string) => ['agents', id] as const,
  },
  runs: {
    all: ['runs'] as const,
    byAgent: (agentId: string) => ['runs', 'agent', agentId] as const,
    detail: (id: string) => ['runs', id] as const,
  },
  credits: {
    balance: ['credits', 'balance'] as const,
    history: ['credits', 'history'] as const,
  },
}
```

### Query Composable (queries/useAgents.ts)
```typescript
import type { Agent } from '~/types/agent'
import { queryKeys } from '~/queries/keys'

export function useAgentsQuery() {
  const { api } = useApi()

  return useQuery({
    queryKey: queryKeys.agents.all,
    queryFn: () => api<{ data: Agent[] }>('/api/v1/agents'),
  })
}
```

### Mutation with Cache Invalidation
```typescript
export function useCreateAgentMutation() {
  const { api } = useApi()
  const queryClient = useQueryClient()

  return useMutation({
    mutationFn: (data: AgentCreate) =>
      api('/api/v1/agents', { method: 'POST', body: data }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: queryKeys.agents.all })
    },
  })
}
```

### Usage in Pages/Components
```vue
<script setup lang="ts">
// useQuery and useMutation are auto-imported (nuxt-query)
// useToast is auto-imported (Nuxt UI)
const { data: agents, isLoading } = useAgentsQuery()
const createAgent = useCreateAgentMutation()

async function handleCreate(data: AgentCreate) {
  await createAgent.mutateAsync(data)
  useToast().add({ title: 'Agent created' })
}
</script>
```

## API Client (composables/useApi.ts)
```typescript
export function useApi() {
  const config = useRuntimeConfig()

  const api = $fetch.create({
    baseURL: config.public.apiBase,
    onRequest({ options }) {
      const token = useCookie('access_token').value
      if (token) {
        options.headers.set('Authorization', `Bearer ${token}`)
      }
    },
    onResponseError({ response }) {
      if (response.status === 401) {
        navigateTo('/login')
      }
    },
  })

  return { api }
}
```

## Nuxt UI Guidelines

### Always prefer Nuxt UI over custom HTML
```vue
<!-- WRONG -->
<button class="bg-blue-500 text-white px-4 py-2 rounded">Save</button>

<!-- RIGHT -->
<UButton label="Save" color="primary" />
```

### Form with Validation
```vue
<script setup lang="ts">
import * as v from 'valibot'

const schema = v.object({
  name: v.pipe(v.string(), v.minLength(1, 'Required')),
  system_prompt: v.pipe(v.string(), v.minLength(10, 'Too short')),
})

type FormData = v.InferOutput<typeof schema>

const state = reactive<FormData>({
  name: '',
  system_prompt: '',
})
</script>

<template>
  <UForm :schema="schema" :state="state" @submit="onSubmit">
    <UFormField label="Name" name="name">
      <UInput v-model="state.name" />
    </UFormField>
    <UButton type="submit" label="Create" />
  </UForm>
</template>
```

## Performance
- Use TanStack Query for ALL API calls — never raw $fetch in onMounted
- Use `staleTime` to avoid unnecessary refetches
- Lazy load heavy components: `<LazyAgentRunLog />` (Nuxt adds Lazy prefix)
- Use `<NuxtImg>` for optimized images
- Check bundle: `npx nuxi analyze`