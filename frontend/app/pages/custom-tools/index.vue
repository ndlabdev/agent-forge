<script setup lang="ts">
import { getErrorMessage } from '~/utils/error'

definePageMeta({ middleware: 'auth', keepalive: true })

// docs/CUSTOM_TOOLS_PLAN.md CT2 — like MCP Servers and Prompt Library.
const { data: userData } = useUserQuery()
const tierBlocked = computed(() => (userData.value?.data?.tier ?? 'free') === 'free')
const { org } = useOrgRole()

const search = ref('')
const searched = refDebounced(search, 300)
const method = ref<string>('all')
const filters = computed(() => ({ search: searched.value.trim() || undefined, method: method.value === 'all' ? undefined : method.value }))
const { data, isLoading, isError, error, refetch } = useCustomToolsQuery(filters)

const scope = ref<'all' | 'mine' | 'org'>('all')
const scopeItems = computed(() => [
  { label: 'All', value: 'all' },
  { label: 'Mine', value: 'mine' },
  { label: org.value?.name ?? 'Organization', value: 'org' }
])
const all = computed(() => data.value?.data ?? [])
const tools = computed(() => all.value.filter(t => scope.value === 'all' || (scope.value === 'org') === !!t.org_id))
const filtered = computed(() => !!filters.value.search || !!filters.value.method || scope.value !== 'all')
const METHODS = [{ label: 'Any method', value: 'all' }, ...['GET', 'POST', 'PUT', 'PATCH', 'DELETE'].map(m => ({ label: m, value: m }))]

function clearFilters() {
  search.value = ''
  method.value = 'all'
  scope.value = 'all'
}
</script>

<template>
  <UDashboardPanel id="custom-tools">
    <template #header>
      <UDashboardNavbar title="Custom Tools">
        <template #leading>
          <UDashboardSidebarCollapse />
        </template>
        <template #right>
          <UButton
            v-if="!tierBlocked"
            to="/custom-tools/new"
            icon="i-lucide-plus"
            label="New tool"
            size="sm"
            class="primary-aa"
          />
        </template>
      </UDashboardNavbar>
    </template>

    <template #body>
      <div class="primary-aa space-y-5">
        <div
          v-if="tierBlocked"
          class="flex flex-col items-center justify-center gap-3 rounded-xl border border-default bg-muted/20 p-8 text-center"
        >
          <UIcon
            name="i-lucide-lock"
            class="size-8 text-toned"
          />
          <p class="text-sm font-semibold">
            Custom tools come with Pro
          </p>
          <p class="text-sm text-toned">
            Let your agents call your own APIs.
          </p>
          <UButton
            to="/settings/billing"
            size="sm"
            label="View plans"
          />
        </div>

        <template v-else>
          <p class="text-sm text-toned max-w-3xl">
            Let your agents call an API of yours: you describe the request, the model fills in its parameters. Keys stay in Secrets, and tools that change something ask before running.
          </p>
          <div class="flex flex-wrap items-center gap-2">
            <UInput
              v-model="search"
              icon="i-lucide-search"
              placeholder="Search tools"
              aria-label="Search tools"
              class="w-full sm:w-64"
            />
            <USelect
              v-model="method"
              :items="METHODS"
              aria-label="Method"
              class="w-40"
            />
            <UTabs
              v-if="org"
              v-model="scope"
              :items="scopeItems"
              :content="false"
              size="sm"
              aria-label="Whose tools"
              :ui="{ trigger: 'data-[state=inactive]:text-toned' }"
            />
          </div>

          <div
            v-if="isLoading"
            class="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 gap-4"
            aria-busy="true"
          >
            <USkeleton
              v-for="i in 3"
              :key="i"
              class="h-40 rounded-2xl"
            />
          </div>
          <UAlert
            v-else-if="isError"
            color="error"
            variant="subtle"
            icon="i-lucide-circle-x"
            title="Couldn't load your tools"
            :description="getErrorMessage(error, '')"
            :actions="[{ label: 'Try again', color: 'neutral', variant: 'outline', onClick: () => { refetch() } }]"
          />
          <UEmpty
            v-else-if="!all.length && !filtered"
            icon="i-lucide-wrench"
            title="No custom tools yet"
            description="Describe a request to an API — or paste a cURL command — and your agents can call it."
            :actions="[{ label: 'New tool', icon: 'i-lucide-plus', to: '/custom-tools/new' }]"
          />
          <div
            v-else-if="!tools.length"
            class="text-center py-12"
          >
            <UIcon
              name="i-lucide-search-x"
              class="size-10 text-toned mx-auto mb-3"
            />
            <p class="text-sm font-medium">
              Nothing matches
            </p>
            <UButton
              variant="outline"
              color="neutral"
              size="sm"
              class="mt-4"
              label="Clear filters"
              @click="clearFilters"
            />
          </div>
          <div
            v-else
            class="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 gap-4"
          >
            <CustomToolCard
              v-for="t in tools"
              :key="t.id"
              :tool="t"
              :org-name="org?.name"
            />
          </div>
        </template>
      </div>
    </template>
  </UDashboardPanel>
</template>
