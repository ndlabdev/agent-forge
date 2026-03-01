---
name: frontend
description: Frontend architecture, component patterns, API integration, and UI guidelines for AgentForge using Nuxt 4, Nuxt UI v4, and TanStack Query. Use when building pages, components, layouts, forms, API calls, state management, or any frontend work.
---

# AgentForge — Frontend

## Tech Stack
- Framework: Nuxt 4 (Vue 3 Composition API + TypeScript, SSR disabled — SPA)
- UI Library: Nuxt UI v4 (125+ components, Tailwind CSS v4, Reka UI)
- Data Fetching: TanStack Query via @peterbud/nuxt-query
- Validation: Valibot (lightweight, tree-shakeable)
- Icons: Lucide via Nuxt Icon (@nuxt/icon) — prefix `i-lucide-`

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

### Composables
Nuxt auto-imports from `composables/` (top-level files only).
`composables/useApi.ts` → `useApi()` available everywhere

### Utils
Same rules as composables — `utils/` top-level files auto-imported.

### Pages
File-based routing — no manual route config needed.

### No manual imports needed for:
- Vue APIs: `ref`, `computed`, `watch`, `onMounted`, etc.
- Nuxt APIs: `useRoute`, `useRouter`, `navigateTo`, `useCookie`, etc.
- Nuxt UI: `useToast`, `useOverlay`, all `<U...>` components
- TanStack Query: `useQuery`, `useMutation`, `useQueryClient`, `useInfiniteQuery`
- Your own composables and utils (top-level files)

## Project Structure (actual)

```
frontend/app/
├── pages/
│   ├── index.vue                # Dashboard
│   ├── login.vue                # Login form
│   ├── register.vue             # Registration form
│   ├── agents/
│   │   ├── index.vue            # Agent list with filters
│   │   ├── new.vue              # Create agent form
│   │   └── [id].vue             # Agent detail + run trigger
│   ├── runs/
│   │   ├── index.vue            # Run history with filters
│   │   └── [id].vue             # Run detail + live stream
│   └── settings/
│       ├── index.vue            # Profile settings
│       └── billing.vue          # Credits + plans + transactions
├── components/
│   ├── UserMenu.vue             → <UserMenu />
│   ├── agent/
│   │   ├── Card.vue             → <AgentCard />
│   │   ├── DeleteModal.vue      → <AgentDeleteModal />
│   │   ├── FilterBar.vue        → <AgentFilterBar />
│   │   └── Form.vue             → <AgentForm />
│   ├── billing/
│   │   ├── CreditBalance.vue    → <BillingCreditBalance />
│   │   └── TransactionHistory.vue → <BillingTransactionHistory />
│   ├── common/
│   │   ├── EmptyState.vue       → <CommonEmptyState />
│   │   └── PageHeader.vue       → <CommonPageHeader />
│   ├── dashboard/
│   │   ├── AgentsList.vue       → <DashboardAgentsList />
│   │   ├── QuickActions.vue     → <DashboardQuickActions />
│   │   ├── RecentRuns.vue       → <DashboardRecentRuns />
│   │   └── StatsGrid.vue        → <DashboardStatsGrid />
│   └── run/
│       ├── Card.vue             → <RunCard />
│       ├── CreateModal.vue      → <RunCreateModal />
│       ├── EmptyFilter.vue      → <RunEmptyFilter />
│       ├── FilterBar.vue        → <RunFilterBar />
│       ├── LiveStream.vue       → <RunLiveStream />
│       ├── StatusBadge.vue      → <RunStatusBadge />
│       ├── StepsTimeline.vue    → <RunStepsTimeline />
│       └── Timeline.vue         → <RunTimeline />
├── composables/
│   ├── useApi.ts                # $fetch wrapper with JWT + auto-refresh
│   └── useWebSocket.ts          # WebSocket for run live stream
├── queries/
│   ├── keys.ts                  # Query key factory
│   ├── useAgents.ts             # CRUD + infinite list
│   ├── useAuth.ts               # login, register, logout mutations
│   ├── useBilling.ts            # checkout mutation + transactions query
│   ├── useCredits.ts            # credit balance (wraps useUser)
│   ├── useRuns.ts               # infinite list + detail + start mutation
│   └── useUser.ts               # GET /users/me
├── types/
│   ├── agent.ts
│   ├── api.ts                   # ApiResponse<T> generic
│   ├── run.ts
│   └── user.ts
├── validations/
│   ├── agent.ts                 # Valibot schema for agent form
│   └── auth.ts                  # Valibot schema for login/register
├── utils/
│   ├── constants.ts             # MODEL_OPTIONS, filter options, AVAILABLE_TOOLS
│   ├── error.ts                 # API error parsing
│   └── formatters.ts            # Date, duration, number formatters
├── layouts/
│   ├── default.vue              # App shell: sidebar + header + CreditBalance
│   └── auth.vue                 # Centered layout for login/register
├── middleware/
│   └── auth.ts                  # Redirect to /login if no token
└── assets/css/
    └── main.css                 # Tailwind + Nuxt UI imports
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

### Responsive + Dark Mode (REQUIRED)
- All grids: `grid-cols-1 sm:grid-cols-3` (mobile-first)
- Flex layouts: `flex-col sm:flex-row`
- Spacing: `p-4 sm:p-6` or `gap-3 sm:gap-4`
- Dark mode: `bg-white dark:bg-gray-900`, `border-gray-200 dark:border-gray-800`
- On gradient backgrounds: use native `<button>` instead of `<UButton>` to avoid Nuxt UI color overrides

## TanStack Query Patterns

### Query Key Factory (`queries/keys.ts`)
```typescript
export const queryKeys = {
  user: { me: ['user', 'me'] as const },
  agents: {
    all: ['agents'] as const,
    filtered: (filters: object) => ['agents', filters] as const,
    detail: (id: string) => ['agents', id] as const,
  },
  runs: {
    all: ['runs'] as const,
    filtered: (filters: object) => ['runs', filters] as const,
    byAgent: (agentId: string) => ['runs', 'agent', agentId] as const,
    detail: (id: string) => ['runs', id] as const,
  },
  credits: { balance: ['credits', 'balance'] as const },
  billing: {
    transactions: (page: number) => ['billing', 'transactions', page] as const,
  },
}
```

### Query Composable Pattern
```typescript
import type { Agent } from '~/types/agent'
import type { ApiResponse } from '~/types/api'
import { queryKeys } from '~/queries/keys'

export function useAgentsQuery() {
  const { api } = useApi()
  return useQuery({
    queryKey: queryKeys.agents.all,
    queryFn: () => api<ApiResponse<Agent[]>>('/agents'),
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
      api('/agents', { method: 'POST', body: data }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: queryKeys.agents.all })
    },
  })
}
```

## API Client (`composables/useApi.ts`)
- Uses Nuxt's `$fetch` (ofetch) with `baseURL: runtimeConfig.public.apiBase`
- JWT access token stored in `useState('access-token')`
- Auto-refresh on 401: silently calls `/auth/refresh`, retries request
- Second 401 triggers `forceLogout()` → clear token → navigate to `/login`
- All requests include `credentials: 'include'` for cookie-based refresh token

## Nuxt UI Guidelines
- Always prefer Nuxt UI components over custom HTML
- Use `<UButton>`, `<UInput>`, `<USelect>`, `<UModal>`, `<UForm>`, etc.
- Form validation via `<UForm :schema="valibotSchema" :state="state">`
- Toast notifications via `useToast().add({ title, description, color })`

## Performance
- Use TanStack Query for ALL API calls — never raw $fetch in onMounted
- Use `staleTime` to avoid unnecessary refetches (default: 60s)
- Use `placeholderData: (prev) => prev` for keepPreviousData on filtered queries
- Lazy load heavy components: `<LazyComponentName />`
