<script setup lang="ts">
import type { MarketplaceFilters } from '~/types/agent'
import { useMarketplaceQuery, useCloneAgentMutation } from '~/queries/useMarketplace'

definePageMeta({ middleware: 'auth', keepalive: true })

const filters = ref<MarketplaceFilters>({})

const {
  data: marketplaceData,
  isLoading,
  hasNextPage,
  isFetchingNextPage,
  fetchNextPage
} = useMarketplaceQuery(filters)

const agents = computed(() => marketplaceData.value?.pages.flatMap(p => p.data) ?? [])
const total = computed(() => marketplaceData.value?.pages[0]?.meta?.total ?? 0)

const { mutateAsync: cloneAgent, isPending: isCloning } = useCloneAgentMutation()
const toast = useToast()
const cloningId = ref<string | null>(null)

async function handleClone(agentId: string) {
  cloningId.value = agentId
  try {
    const result = await cloneAgent(agentId)
    toast.add({ title: 'Agent cloned', description: 'The agent has been added to your collection.', color: 'success' })
    await navigateTo(`/agents/${result.data.id}`)
  } catch (err: unknown) {
    const msg = getErrorMessage(err, 'Failed to clone agent.')
    toast.add({ title: 'Error', description: msg, color: 'error' })
  } finally {
    cloningId.value = null
  }
}

const hasFilters = computed(() =>
  !!(filters.value.search || filters.value.model || filters.value.tool)
)

function clearFilters() {
  filters.value = {}
}
</script>

<template>
  <UDashboardPanel id="marketplace">
    <template #header>
      <UDashboardNavbar>
        <template #leading>
          <UDashboardSidebarCollapse />
          <div class="flex items-center gap-2">
            <div class="flex items-center justify-center w-7 h-7 rounded-lg bg-linear-to-br from-primary-500 to-primary-600">
              <UIcon
                name="i-lucide-store"
                class="w-4 h-4 text-white"
              />
            </div>
            <div>
              <h1 class="text-sm font-semibold">
                Marketplace
              </h1>
            </div>
          </div>
        </template>

        <template #trailing>
          <span
            v-if="!isLoading && total > 0"
            class="text-xs text-muted font-medium bg-gray-100 dark:bg-gray-800 px-2.5 py-1 rounded-full"
          >
            {{ total }} agent{{ total !== 1 ? 's' : '' }}
          </span>
        </template>
      </UDashboardNavbar>
    </template>

    <template #body>
      <div class="space-y-5">
        <!-- Loading -->
        <div
          v-if="isLoading"
          class="space-y-4"
        >
          <div class="flex gap-3">
            <USkeleton
              v-for="i in 3"
              :key="i"
              class="h-9 w-36 rounded-lg"
            />
          </div>
          <div class="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 2xl:grid-cols-4 gap-4">
            <div
              v-for="i in 8"
              :key="i"
              class="rounded-2xl border border-gray-200 dark:border-gray-800 p-4 space-y-3"
            >
              <div class="flex items-start gap-3">
                <USkeleton class="w-10 h-10 rounded-xl" />
                <div class="flex-1 space-y-2">
                  <USkeleton class="h-4 w-3/4 rounded" />
                  <USkeleton class="h-3 w-1/2 rounded" />
                </div>
              </div>
              <USkeleton class="h-3 w-full rounded" />
              <USkeleton class="h-3 w-2/3 rounded" />
              <div class="flex gap-2 pt-2 border-t border-gray-100 dark:border-gray-800">
                <USkeleton class="h-3 w-12 rounded" />
                <USkeleton class="h-3 w-12 rounded" />
                <USkeleton class="h-3 w-12 rounded" />
              </div>
            </div>
          </div>
        </div>

        <!-- Empty (no public agents, no filters) -->
        <div
          v-else-if="total === 0 && !hasFilters"
          class="flex flex-col items-center justify-center py-20"
        >
          <div class="flex items-center justify-center w-16 h-16 rounded-2xl bg-gray-100 dark:bg-gray-800 mb-4">
            <UIcon
              name="i-lucide-store"
              class="w-8 h-8 text-muted"
            />
          </div>
          <h3 class="text-base font-semibold mb-1">
            No public agents yet
          </h3>
          <p class="text-sm text-muted max-w-sm text-center">
            Public agents from the community will appear here. Publish your first agent to get started!
          </p>
        </div>

        <!-- Content -->
        <template v-else>
          <AgentFilterBar
            v-model="filters"
            :total="total"
          />

          <div
            v-if="agents.length > 0"
            class="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 2xl:grid-cols-4 gap-4"
          >
            <MarketplaceCard
              v-for="agent in agents"
              :key="agent.id"
              :agent="agent"
              :cloning="cloningId === agent.id"
              :disabled="isCloning"
              @clone="handleClone"
            />
          </div>

          <!-- No results for filter -->
          <div
            v-if="agents.length === 0 && !isLoading"
            class="flex flex-col items-center justify-center py-16"
          >
            <div class="flex items-center justify-center w-14 h-14 rounded-2xl bg-gray-100 dark:bg-gray-800 mb-4">
              <UIcon
                name="i-lucide-search-x"
                class="w-7 h-7 text-muted"
              />
            </div>
            <p class="text-sm font-medium mb-1">
              No agents found
            </p>
            <p class="text-xs text-muted mb-4">
              Try adjusting your search or filters.
            </p>
            <UButton
              variant="soft"
              color="neutral"
              size="sm"
              icon="i-lucide-x"
              @click="clearFilters"
            >
              Clear all filters
            </UButton>
          </div>

          <!-- Load more -->
          <div
            v-if="hasNextPage"
            class="flex justify-center pt-4 pb-2"
          >
            <UButton
              variant="soft"
              color="neutral"
              :loading="isFetchingNextPage"
              icon="i-lucide-chevrons-down"
              @click="fetchNextPage()"
            >
              Load more agents
            </UButton>
          </div>
        </template>
      </div>
    </template>
  </UDashboardPanel>
</template>
