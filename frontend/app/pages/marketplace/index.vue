<script setup lang="ts">
import type { AgentFilters } from '~/types/agent'
import { useMarketplaceQuery, useCloneAgentMutation } from '~/queries/useMarketplace'

definePageMeta({ middleware: 'auth', keepalive: true })

const filters = ref<AgentFilters>({})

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
      <UDashboardNavbar title="Marketplace">
        <template #leading>
          <UDashboardSidebarCollapse />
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
          <div class="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 gap-4">
            <USkeleton
              v-for="i in 6"
              :key="i"
              class="h-44 rounded-lg"
            />
          </div>
        </div>

        <!-- Empty (no public agents, no filters) -->
        <CommonEmptyState
          v-else-if="total === 0 && !hasFilters"
          icon="i-lucide-store"
          title="No public agents yet"
          description="Public agents from the community will appear here."
        />

        <!-- Content -->
        <template v-else>
          <AgentFilterBar
            v-model="filters"
            :total="total"
          />

          <div
            v-if="agents.length > 0"
            class="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 gap-4"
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
            class="text-center py-12"
          >
            <UIcon
              name="i-lucide-search-x"
              class="w-10 h-10 text-muted mx-auto mb-3"
            />
            <p class="text-sm font-medium">
              No agents found
            </p>
            <p class="text-xs text-muted mt-1">
              Try adjusting your filters.
            </p>
            <UButton
              variant="outline"
              color="neutral"
              size="sm"
              class="mt-4"
              @click="clearFilters"
            >
              Clear all filters
            </UButton>
          </div>

          <!-- Load more -->
          <div
            v-if="hasNextPage"
            class="flex justify-center pt-2"
          >
            <UButton
              variant="outline"
              color="neutral"
              :loading="isFetchingNextPage"
              icon="i-lucide-chevrons-down"
              @click="fetchNextPage()"
            >
              Load more
            </UButton>
          </div>
        </template>
      </div>
    </template>
  </UDashboardPanel>
</template>
