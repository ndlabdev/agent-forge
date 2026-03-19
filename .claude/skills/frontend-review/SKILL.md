---
name: frontend-review
description: Review frontend Nuxt 4 / Vue 3 code for architecture, TypeScript, reactivity, TanStack Query, Valibot, Nuxt UI v4, and best practices. Use when writing or modifying frontend code, asked to review/audit/optimize frontend, or before deploying.
---

# AgentForge — Frontend Code Review

## How to execute
1. Run `git diff` (or `git diff HEAD` if staged) to identify changed files
2. If no changes, review files the user mentioned or most recently modified frontend files
3. Launch **3 review agents in parallel**, passing the full diff/file list:
   - Agent 1: Architecture & TypeScript
   - Agent 2: Reactivity, Performance & Data Fetching
   - Agent 3: UI, Forms & Code Quality
4. Fix each issue directly — do not just report
5. After fixes, run `cd frontend && bun run lint` and `bun run typecheck` to verify

For full frontend reference details, see [reference.md](reference.md).

## Agent 1: Architecture & TypeScript

### Component Architecture
- Page files contain NO business logic — delegate to child components
- Components > 150 lines → split into smaller focused components
- Single responsibility per component (display, form, modal, filter)
- Shared patterns in `components/common/` (ConfirmModal, PageHeader, EmptyState)
- Domain components grouped by folder: `agent/`, `run/`, `workflow/`, `admin/`

### Component Naming
- NEVER duplicate folder name in filename: `agent/Card.vue` NOT `agent/AgentCard.vue`
- Auto-imported as `<FolderName />`: `agent/Card.vue` → `<AgentCard />`
- PascalCase in template: `<AgentCard />` not `<agent-card />`

### Props & Events
- Props: `defineProps<Props>()` with TypeScript interface
- Events: `defineEmits<{ event: [payload: Type] }>()`
- Props DOWN, events UP — no child mutating parent state
- No prop drilling > 2 levels — use composables or provide/inject

### TypeScript Strictness
- All props, emits, function params typed — no exceptions
- No `as any` — use proper types or `unknown` with type guards
- API response types match backend schemas (defined in `types/`)
- No duplicate type definitions — single source in `types/`
- `import type {}` for type-only imports (tree-shaking)
- Discriminated unions where applicable (e.g., `step_type: 'agent' | 'condition'`)

### Auto-Imports — What NOT to manually import
NEVER add import statements for these (Nuxt auto-imports them):
- **Vue**: `ref`, `reactive`, `computed`, `watch`, `watchEffect`, `onMounted`, `nextTick`, `toRef`, `toRefs`, `toRaw`, `toValue`, `unref`, `provide`, `inject`, `shallowRef`
- **Nuxt**: `useRoute`, `useRouter`, `navigateTo`, `useCookie`, `useRuntimeConfig`, `useState`, `definePageMeta`
- **Nuxt UI**: all `U*` components, `useToast`, `useOverlay`
- **TanStack Query**: `useQuery`, `useMutation`, `useQueryClient`, `useInfiniteQuery`, `keepPreviousData`
- **VueUse**: `refDebounced`, `useLocalStorage`, `useClipboard`, `useDebounceFn`
- **App composables/utils**: everything in `composables/` and `utils/`

Only import explicitly: `types/`, `queries/keys.ts`, `validations/`, `valibot`, named constants

## Agent 2: Reactivity, Performance & Data Fetching

### Reactivity
- `computed()` for derived state — NEVER recalculate in template expressions
- `ref()` for primitives, `reactive()` for form objects
- NEVER destructure `reactive()` — loses reactivity (use `toRefs()`)
- State from props → `computed()`, not `watch` + manual sync
- Debounce user input: `refDebounced()` — never raw `watch` on search
- Watch `array.value.length` instead of deep watch for scroll triggers
- Auto-scroll: `behavior: 'auto'` not `'smooth'` (jank on frequent updates)

### v-for & Rendering
- All `v-for` have unique `:key` — prefer `item.id` over `index`
- NEVER `index` as key on lists that reorder/filter/insert
- `v-if` and `v-for` NEVER on same element — use `<template v-for>`
- Large lists (100+): pagination or virtual scrolling

### TanStack Query
- All queries use centralized `queryKeys` from `queries/keys.ts`
- Keys hierarchical: `queryKeys.domain.all`, `.detail(id)`, `.filtered(filters)`
- Parameterized keys: `computed(() => queryKeys.domain.detail(toValue(id)))`
- `staleTime`: 60s detail, 2min lists
- `enabled`: `computed(() => !!id)` for conditional queries
- `placeholderData: keepPreviousData` for filter transitions
- Access data: `data.value?.data` (ApiResponse wrapper)
- Infinite queries: `getNextPageParam` reads `lastPage.meta?.next_cursor`
- Pages flattened: `computed(() => data.value?.pages.flatMap(p => p.data) ?? [])`
- Mutations `onSuccess`: invalidate `.all` for create/delete, `.all` + `.detail(id)` for update
- Errors: `try/catch` around `mutateAsync()` → toast with `getErrorMessage(err)`
- Loading: `mutation.isPending.value` on submit button

## Agent 3: UI, Forms & Code Quality

### Nuxt UI v4 (https://ui.nuxt.com/)
- Use Nuxt UI components — NEVER raw HTML for buttons, inputs, selects, modals, toasts, badges
- Layout: `<UDashboardPanel>` with `<template #header>` and `<template #body>`
- Navbar: `<UDashboardNavbar>` inside panel header
- Icons: Lucide `icon="i-lucide-{name}"` — not other sets
- Buttons: `solid` (primary), `outline` (secondary), `ghost` (subtle)
- Destructive: `color="error"`
- Modals: `<UModal v-model:open="open">`
- Toasts: `toast.add({ title, color: 'success'|'error', description })`
- Loading: `<USkeleton>` matching content shape — not spinners
- Empty: message + action button ("No agents yet" + "Create Agent")

### Forms & Validation (Valibot)
- Schemas in `validations/<domain>.ts` — NOT inline
- Schema synced with backend Pydantic constraints
- `v.pipe()` for chained: `v.pipe(v.string(), v.nonEmpty(), v.maxLength(200))`
- Type inferred: `type FormType = v.InferOutput<typeof schema>`
- `<UForm :schema :state @submit>` + `<UFormField name="exact_match">`
- State: `reactive<FormType>({...})` with defaults
- Submit emits to parent — component doesn't call API
- Edit forms: `watch(source, cb, { immediate: true })`, `toRaw()` for copy

### Tailwind CSS v4
- Utility classes only — no custom CSS unless necessary
- Dark mode: `dark:` prefix
- Responsive: mobile-first `sm:` `md:` `lg:`
- Nuxt UI tokens: `text-primary`, `bg-elevated`, `text-muted`, `border-default`
- Colors: primary=blue, neutral=slate, success=emerald, error=red, warning=amber

### Code Quality
- Zero ESLint errors (`bun run lint`)
- Zero TypeScript errors (`bun run typecheck`)
- No unused `ref()`, `computed()`, event handlers
- No commented-out code
- No manual imports for auto-imported APIs
- Magic strings/numbers → `utils/constants.ts`
- Formatting → `utils/formatters.ts`

## Output Format

```
## Architecture & TypeScript
- [SPLIT] Component too large → Split into ...
- [TYPE] Missing type / any → Fixed
- [IMPORT] Unnecessary manual import → Removed

## Reactivity & Data Fetching
- [PERF] Unnecessary re-render → Fixed with computed()
- [QUERY] TanStack misuse → Fixed
- [CACHE] Missing invalidation → Added

## UI, Forms & Quality
- [UI] Not using Nuxt UI → Replaced
- [VALIDATION] Missing constraint → Added
- [LINT] ESLint/TS error → Fixed
- [DEAD] Dead code → Removed
```

Priority: Architecture → TypeScript → Reactivity → Data Fetching → Forms → UI → Cleanup
