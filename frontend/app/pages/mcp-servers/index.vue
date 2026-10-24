<script setup lang="ts">
import { getErrorMessage } from '~/utils/error'
import { mcpStatusOf } from '~/utils/mcp'

definePageMeta({ middleware: 'auth', keepalive: true })

// docs/MCP_SERVERS_PLAN.md §8.2
const { data: userData } = useUserQuery()
const tierBlocked = computed(() => (userData.value?.data?.tier ?? 'free') === 'free')
const { org } = useOrgRole()

const search = ref('')
const searched = refDebounced(search, 300)
const filters = computed(() => ({ search: searched.value.trim() || undefined }))
const { data, isLoading, isError, error, refetch } = useMcpServersQuery(filters)

const scope = ref<'all' | 'mine' | 'org'>('all')
const scopeItems = computed(() => [
  { label: 'All', value: 'all' },
  { label: 'Mine', value: 'mine' },
  { label: org.value?.name ?? 'Organization', value: 'org' }
])

const all = computed(() => data.value?.data ?? [])
// What needs someone first: errors and changed tools, then the rest as they came.
const RANK = { needs_sign_in: 0, error: 0, tools_changed: 1, not_checked: 2, connected: 3 } as const
const servers = computed(() => all.value
  .filter(s => scope.value === 'all' || (scope.value === 'org') === !!s.org_id)
  .map((s, i) => ({ s, i }))
  .sort((a, b) => RANK[mcpStatusOf(a.s)] - RANK[mcpStatusOf(b.s)] || a.i - b.i)
  .map(x => x.s))
const filtered = computed(() => !!searched.value.trim() || scope.value !== 'all')

function clearFilters() {
  search.value = ''
  scope.value = 'all'
}
</script>

<template>
  <UDashboardPanel id="mcp-servers">
    <template #header>
      <UDashboardNavbar title="MCP Servers">
        <template #leading>
          <UDashboardSidebarCollapse />
        </template>
        <template #right>
          <UButton
            v-if="!tierBlocked"
            to="/mcp-servers/new"
            icon="i-lucide-plus"
            label="Add server"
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
          <div>
            <p class="text-sm font-semibold">
              MCP servers come with Pro
            </p>
            <p class="text-sm text-toned mt-1">
              Give your agents tools from other apps through MCP.
            </p>
          </div>
          <UButton
            to="/settings/billing"
            size="sm"
            label="View plans"
          />
        </div>

        <template v-else>
          <p class="text-sm text-toned max-w-3xl">
            Give your agents tools from other apps (Linear, Notion, your own API…) through MCP. You choose which tools they get, and a tool that changes waits for your review.
          </p>

          <div class="flex flex-wrap items-center gap-2">
            <UInput
              v-model="search"
              icon="i-lucide-search"
              placeholder="Search servers"
              aria-label="Search servers"
              class="w-full sm:w-64"
            />
            <UTabs
              v-if="org"
              v-model="scope"
              :items="scopeItems"
              :content="false"
              size="sm"
              aria-label="Whose servers"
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
            title="Couldn't load your MCP servers"
            :description="getErrorMessage(error, '')"
            :actions="[{ label: 'Try again', color: 'neutral', variant: 'outline', onClick: () => { refetch() } }]"
          />

          <UEmpty
            v-else-if="!all.length && !filtered"
            icon="i-lucide-server"
            title="No MCP servers yet"
            description="Add one to give your agents tools from other apps — you choose which tools, and changes need your review."
            :actions="[{ label: 'Add server', icon: 'i-lucide-plus', to: '/mcp-servers/new' }]"
          />

          <div
            v-else-if="!servers.length"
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
            <McpServerCard
              v-for="s in servers"
              :key="s.id"
              :server="s"
              :org-name="org?.name"
            />
          </div>
        </template>
      </div>
    </template>
  </UDashboardPanel>
</template>
