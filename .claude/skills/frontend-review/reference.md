# Frontend Reference

## Tech Stack
- Nuxt 4.3 (Vue 3 + Vite, SPA mode — `ssr: false`)
- Nuxt UI v4 (Tailwind v4 + Headless UI) — https://ui.nuxt.com/
- TanStack Query via `@peterbud/nuxt-query`
- Valibot 1.0 — schema validation
- VueUse 13 — composition utilities
- Tailwind CSS v4
- TypeScript 5.9
- Bun — package manager
- Icons: Lucide (`i-lucide-*`) + Simple Icons (`i-simple-icons-*`)

## Project Structure
```
frontend/app/
├── pages/              # File-based routing (kebab-case): 46 files
├── components/         # Auto-imported by folder/name: 140+ files
│   ├── common/         # ConfirmModal, PageHeader, EmptyState, FileDropZone, VerificationBanner
│   ├── agent/          # Card, Form, PlaygroundTab, SandboxStream, SelectMenu, ...
│   ├── run/            # Card, CreateModal, LiveStream, StepsTimeline, FilterBar, ...
│   ├── workflow/       # Card, Form, StepList, LiveStream, RunTimeline, ...
│   ├── admin/          # StatsGrid, *Table, *Filters, *DetailModal (26 files)
│   ├── billing/        # BalanceCard, CreditPacks, Plans, TransactionHistory, ...
│   ├── dashboard/      # StatsGrid, RecentRuns, QuickActions, ActivityChart, ...
│   ├── settings/       # ProfileHeader, SecuritySection, DangerZone, TwoFactor*, ...
│   ├── marketplace/    # Card, DetailHeader, ReviewForm, StarRating, ...
│   └── ...             # Other domain folders
├── composables/        # 19 files: useApi, useWebSocket, useTabHash, useAdmin*, ...
├── queries/            # 29 files: keys.ts + use*.ts (TanStack Query hooks)
├── types/              # 26 files: TypeScript interfaces
├── validations/        # 14 files: Valibot schemas
├── utils/              # 7 files: constants, formatters, error, cron, download, ...
├── layouts/            # default (dashboard sidebar), auth (full-screen), admin
├── middleware/          # auth.ts (token guard), admin.ts (role guard)
└── assets/css/         # main.css (@import "tailwindcss"; @import "@nuxt/ui";)
```

## Naming Conventions
| Element | Convention | Example |
|---------|-----------|---------|
| Pages | kebab-case | `knowledge-bases/[id].vue` |
| Components | PascalCase folder + file | `agent/Card.vue` → `<AgentCard />` |
| Composables | `use` prefix | `useApi.ts`, `useTabHash.ts` |
| Query hooks | `use*Query` / `use*Mutation` | `useAgentsQuery()`, `useCreateAgentMutation()` |
| Types | PascalCase interfaces | `AgentOut`, `AgentCreate`, `AgentFilters` |
| Schemas | camelCase + `Schema` | `agentSchema`, `loginSchema` |
| Form types | `*Form` suffix | `AgentForm = v.InferOutput<typeof agentSchema>` |
| Constants | UPPER_SNAKE | `DATE_FILTER_OPTIONS`, `TIER_MAP` |
| Utils | camelCase functions | `formatDuration()`, `getErrorMessage()` |

## Type Naming Suffixes
| Suffix | Purpose | Example |
|--------|---------|---------|
| `Out` | API response | `AgentOut`, `RunOut` |
| `Create` | Create payload | `AgentCreate` |
| `Filters` | Query filters | `AgentFilters`, `RunFilters` |
| `Form` | Form state (Valibot) | `AgentForm`, `LoginForm` |
| `Event` | WebSocket/UI event | `RunEvent`, `WorkflowRunEvent` |

## Page Pattern
```vue
<script setup lang="ts">
definePageMeta({ middleware: 'auth', keepalive: true })

const filters = ref<Filters>({})
const { data, isLoading, hasNextPage, fetchNextPage } = useDomainQuery(filters)
const items = computed(() => data.value?.pages.flatMap(p => p.data) ?? [])
</script>

<template>
  <UDashboardPanel id="page-id">
    <template #header>
      <UDashboardNavbar title="Title">
        <template #trailing><!-- actions --></template>
      </UDashboardNavbar>
    </template>
    <template #body>
      <!-- USkeleton for loading, UEmpty for empty, grid for data -->
    </template>
  </UDashboardPanel>
</template>
```

## Component Pattern
```vue
<script setup lang="ts">
import type { ItemOut } from '~/types/item'

const props = defineProps<{ item: ItemOut }>()
const emit = defineEmits<{ delete: [id: string] }>()

const derived = computed(() => /* ... */)
</script>

<template>
  <div class="tailwind-classes">
    <UButton @click="emit('delete', props.item.id)" />
  </div>
</template>
```

## Query Patterns
```typescript
// Infinite list with filters
export function useItemsQuery(filters: MaybeRef<Filters> = {}) {
  const { api } = useApi()
  return useInfiniteQuery({
    queryKey: computed(() => queryKeys.items.filtered(toValue(filters))),
    queryFn: ({ pageParam }) => {
      const params = new URLSearchParams({ limit: '20' })
      if (pageParam) params.set('cursor', pageParam)
      return api<ApiResponse<ItemOut[]>>(`/items?${params}`)
    },
    initialPageParam: undefined as string | undefined,
    getNextPageParam: lastPage => lastPage.meta?.next_cursor ?? undefined,
    placeholderData: keepPreviousData,
    staleTime: 2 * 60_000
  })
}

// Detail query
export function useItemQuery(id: MaybeRefOrGetter<string>) {
  const { api } = useApi()
  return useQuery({
    queryKey: computed(() => queryKeys.items.detail(toValue(id))),
    queryFn: () => api<ApiResponse<ItemOut>>(`/items/${toValue(id)}`),
    staleTime: 60_000
  })
}

// Mutation with cache invalidation
export function useCreateItemMutation() {
  const { api } = useApi()
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: (data: ItemCreate) =>
      api<ApiResponse<ItemOut>>('/items', { method: 'POST', body: data }),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: queryKeys.items.all })
  })
}
```

## Validation Pattern
```typescript
import * as v from 'valibot'

export const itemSchema = v.object({
  name: v.pipe(v.string(), v.nonEmpty('Required'), v.maxLength(200, 'Max 200')),
  description: v.pipe(v.string(), v.maxLength(5000)),
  count: v.pipe(v.number(), v.minValue(1), v.maxValue(100))
})

export type ItemForm = v.InferOutput<typeof itemSchema>
```

## Form Pattern
```vue
<UForm :schema="itemSchema" :state="state" @submit="onSubmit">
  <UFormField label="Name" name="name" required>
    <UInput v-model="state.name" class="w-full" />
  </UFormField>
  <UButton type="submit" :loading="isPending">Save</UButton>
</UForm>
```

## Composable Pattern
```typescript
export function useXxx() {
  const { api } = useApi()
  const state = ref(initialValue)
  const derived = computed(() => /* ... */)
  function action() { /* ... */ }
  return { state, derived, action }
}
```

## WebSocket Pattern
```typescript
// Shared base in useWebSocket.ts
export function useRunWebSocket(runId: string) {
  return useStreamWebSocket(`/runs/${runId}/ws`)
}
export function useSandboxWebSocket(id: string) {
  return useStreamWebSocket(`/runs/sandbox/${id}/ws`)
}
// Returns: { events, isDone, isConnected, streamingText, close }
```

## API Client (useApi)
- Token stored in `useState` (client state)
- JWT expiry parsed from payload, 5s buffer
- Refresh deduping (single concurrent refresh)
- Auto-refresh on 401 errors
- `api<T>(url, options)` — generic typed fetcher

## App Configuration
```typescript
// app.config.ts
defineAppConfig({
  ui: { colors: { primary: 'blue', neutral: 'slate' } }
})

// nuxt.config.ts highlights
ssr: false  // SPA mode
modules: ['@nuxt/ui', '@peterbud/nuxt-query', '@vueuse/nuxt', '@nuxt/eslint', 'nuxt-charts', '@nuxtjs/mdc']
nuxtQuery: {
  autoImports: ['useQuery', 'useMutation', 'useQueryClient', 'useInfiniteQuery'],
  queryClientOptions: { defaultOptions: { queries: { staleTime: 60_000, retry: 1, refetchOnWindowFocus: false } } }
}
eslint: { config: { stylistic: { commaDangle: 'never', braceStyle: '1tbs' } } }
```

## CSS Setup
```css
/* assets/css/main.css */
@import "tailwindcss";
@import "@nuxt/ui";
/* + chart tooltip theming variables */
```

## Responsive Breakpoints
- Mobile first: `grid-cols-1 sm:grid-cols-2 lg:grid-cols-3`
- Spacing: `p-4 sm:p-6`, `gap-3 sm:gap-4`
- No fixed widths — `w-full`, `max-w-*`, grid/flex

## Error Handling
```typescript
// utils/error.ts
getErrorMessage(err, fallback)  // Extract nested API error message
classifyError(msg)               // Categorize: timeout, budget_exceeded, rate_limit, tool_error, other

// Usage in mutations
try {
  await mutation.mutateAsync(data)
  toast.add({ title: 'Saved', color: 'success' })
} catch (err) {
  toast.add({ title: 'Error', description: getErrorMessage(err), color: 'error' })
}
```

## Cache Invalidation Strategy
| Action | Invalidate |
|--------|-----------|
| Create | `queryKeys.domain.all` |
| Update | `queryKeys.domain.all` + `queryKeys.domain.detail(id)` |
| Delete | `queryKeys.domain.all` |
| Cross-domain | Related keys (e.g., clone agent → agents + marketplace) |
