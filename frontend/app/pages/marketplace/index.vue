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

const modelColor = (model: string) => {
  switch (model) {
    case 'claude-opus-4-6': return 'warning'
    case 'claude-sonnet-4-6': return 'primary'
    case 'claude-haiku-4-5-20251001': return 'success'
    default: return 'neutral'
  }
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
            <div
              v-for="agent in agents"
              :key="agent.id"
              class="group relative flex flex-col rounded-xl border border-gray-200 dark:border-gray-800 bg-white dark:bg-gray-900 transition-all hover:shadow-md hover:border-gray-300 dark:hover:border-gray-700"
            >
              <!-- Header -->
              <div class="flex items-start gap-3 p-4 pb-3">
                <div class="flex items-center justify-center w-9 h-9 rounded-lg bg-primary-50 dark:bg-primary-950 shrink-0">
                  <UIcon
                    name="i-lucide-bot"
                    class="w-4.5 h-4.5 text-primary"
                  />
                </div>

                <div class="flex-1 min-w-0">
                  <p class="text-sm font-semibold truncate">
                    {{ agent.name }}
                  </p>
                  <p class="text-xs text-muted mt-0.5">
                    by {{ agent.creator_name }}
                  </p>
                  <div class="flex items-center gap-1.5 mt-1">
                    <UBadge
                      size="xs"
                      :color="modelColor(agent.model_preference)"
                      variant="subtle"
                    >
                      {{ MODEL_LABELS[agent.model_preference] ?? agent.model_preference }}
                    </UBadge>
                  </div>
                </div>

                <!-- Clone action -->
                <UTooltip
                  arrow
                  text="Clone to my agents"
                >
                  <UButton
                    icon="i-lucide-copy-plus"
                    size="xs"
                    color="primary"
                    variant="ghost"
                    :loading="cloningId === agent.id"
                    :disabled="isCloning"
                    aria-label="Clone agent"
                    @click="handleClone(agent.id)"
                  />
                </UTooltip>
              </div>

              <!-- Description -->
              <UTooltip
                v-if="agent.description"
                :text="agent.description"
                :delay-duration="500"
              >
                <p class="text-xs leading-4 text-muted px-4 pb-3 max-h-9 overflow-hidden line-clamp-2">
                  {{ agent.description }}
                </p>
              </UTooltip>

              <!-- Tools -->
              <div
                v-if="agent.tools.length > 0"
                class="flex items-center gap-1.5 px-4 pb-3 flex-wrap"
              >
                <span
                  v-for="tool in agent.tools.slice(0, 3)"
                  :key="tool"
                  class="inline-flex items-center gap-1 px-1.5 py-0.5 rounded-md bg-gray-100 dark:bg-gray-800 text-[11px] text-muted font-medium"
                >
                  <UIcon
                    name="i-lucide-wrench"
                    class="w-2.5 h-2.5"
                  />
                  {{ TOOL_FILTER_OPTIONS.find(t => t.value === tool)?.label ?? tool }}
                </span>
                <UTooltip
                  v-if="agent.tools.length > 3"
                  arrow
                  :text="agent.tools.slice(3).map(t => TOOL_FILTER_OPTIONS.find(o => o.value === t)?.label ?? t).join(', ')"
                >
                  <span class="text-[11px] text-muted cursor-default">
                    +{{ agent.tools.length - 3 }}
                  </span>
                </UTooltip>
              </div>

              <!-- Footer stats -->
              <div class="flex items-center gap-4 px-4 py-2.5 border-t border-gray-100 dark:border-gray-800 text-xs text-muted mt-auto">
                <UTooltip
                  arrow
                  text="Clones"
                >
                  <span class="flex items-center gap-1">
                    <UIcon
                      name="i-lucide-copy"
                      class="w-3.5 h-3.5"
                    />
                    {{ agent.clone_count }}
                  </span>
                </UTooltip>
                <UTooltip
                  arrow
                  text="Total runs"
                >
                  <span class="flex items-center gap-1">
                    <UIcon
                      name="i-lucide-play"
                      class="w-3.5 h-3.5"
                    />
                    {{ agent.total_runs }}
                  </span>
                </UTooltip>
                <UTooltip
                  arrow
                  text="Success rate"
                >
                  <span
                    class="flex items-center gap-1"
                    :class="getSuccessRateColor(Math.round(agent.success_rate * 100))"
                  >
                    <UIcon
                      name="i-lucide-check-circle"
                      class="w-3.5 h-3.5"
                    />
                    {{ Math.round(agent.success_rate * 100) }}%
                  </span>
                </UTooltip>
                <UTooltip
                  arrow
                  :text="formatDateTime(agent.created_at)"
                >
                  <span class="ml-auto">
                    {{ formatTimeAgo(agent.created_at) }}
                  </span>
                </UTooltip>
              </div>
            </div>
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
