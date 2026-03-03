<script setup lang="ts">
import type { AgentOut, AgentFilters } from '~/types/agent'
import { useAgentsQuery } from '~/queries/useAgents'

definePageMeta({ middleware: 'auth', keepalive: true })

const filters = ref<AgentFilters>({})

const {
  data: agentsData,
  isLoading,
  hasNextPage,
  isFetchingNextPage,
  fetchNextPage
} = useAgentsQuery(filters)

const agents = computed(() => agentsData.value?.pages.flatMap(p => p.data) ?? [])
const total = computed(() => agentsData.value?.pages[0]?.meta?.total ?? 0)

const deleteTarget = ref<AgentOut | null>(null)
const runAgentId = ref<string | null>(null)
const showRunModal = ref(false)

function openRunModal(agentId: string) {
  runAgentId.value = agentId
  showRunModal.value = true
}

const hasFilters = computed(() =>
  !!(filters.value.search || filters.value.model || filters.value.tool)
)

function clearFilters() {
  filters.value = {}
}
</script>

<template>
  <UDashboardPanel id="agents">
    <template #header>
      <UDashboardNavbar title="Agents">
        <template #leading>
          <UDashboardSidebarCollapse />
        </template>
        <template #right>
          <UButton
            to="/agents/new"
            icon="i-lucide-plus"
          >
            New Agent
          </UButton>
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
              v-for="i in 3"
              :key="i"
              class="h-32 rounded-lg"
            />
          </div>
        </div>

        <!-- Empty (no agents at all, no filters active) -->
        <CommonEmptyState
          v-else-if="total === 0 && !hasFilters"
          icon="i-lucide-bot"
          title="No agents yet"
          description="Start from a template or create one from scratch."
        >
          <div class="flex gap-2">
            <UButton
              to="/agents/new"
              icon="i-lucide-layout-template"
            >
              Browse Templates
            </UButton>
            <UButton
              to="/agents/new"
              icon="i-lucide-plus"
              variant="outline"
              color="neutral"
              @click.prevent="navigateTo('/agents/new?scratch=1')"
            >
              Start from Scratch
            </UButton>
          </div>
        </CommonEmptyState>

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
            <AgentCard
              v-for="agent in agents"
              :key="agent.id"
              :agent="agent"
              @delete="deleteTarget = agents.find(a => a.id === $event) ?? null"
              @run="openRunModal"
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

      <AgentDeleteModal
        :agent="deleteTarget"
        @close="deleteTarget = null"
      />

      <RunCreateModal
        v-model:open="showRunModal"
        :agent-id="runAgentId"
        @close="runAgentId = null"
      />
    </template>
  </UDashboardPanel>
</template>
