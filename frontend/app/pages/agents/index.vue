<script setup lang="ts">
import type { AgentOut } from '~/types/agent'
import { useAgentsQuery } from '~/queries/useAgents'

definePageMeta({ middleware: 'auth', keepalive: true })

const {
  data: agentsData,
  isLoading,
  hasNextPage,
  isFetchingNextPage,
  fetchNextPage
} = useAgentsQuery()

const agents = computed(() => agentsData.value?.pages.flatMap(p => p.data) ?? [])

const deleteTarget = ref<AgentOut | null>(null)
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
      <div class="space-y-4">
        <p class="text-sm text-muted">
          {{ agents.length }} agent{{ agents.length !== 1 ? 's' : '' }}
        </p>

        <div
          v-if="isLoading"
          class="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 gap-4"
        >
          <USkeleton
            v-for="i in 3"
            :key="i"
            class="h-32 rounded-lg"
          />
        </div>

        <CommonEmptyState
          v-else-if="agents.length === 0"
          icon="i-lucide-bot"
          title="No agents yet"
          description="Create your first agent to get started."
        >
          <UButton
            to="/agents/new"
            icon="i-lucide-plus"
          >
            Create Agent
          </UButton>
        </CommonEmptyState>

        <template v-else>
          <div class="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 gap-4">
            <AgentCard
              v-for="agent in agents"
              :key="agent.id"
              :agent="agent"
              @delete="deleteTarget = agents.find(a => a.id === $event) ?? null"
            />
          </div>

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
    </template>
  </UDashboardPanel>
</template>
