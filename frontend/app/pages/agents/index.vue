<script setup lang="ts">
import type { AgentOut, AgentExport, AgentFilters } from '~/types/agent'
import { useAgentsQuery, useImportAgentMutation, useDeleteAgentMutation } from '~/queries/useAgents'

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
const deleteAgent = useDeleteAgentMutation()

async function confirmDelete() {
  if (!deleteTarget.value) return
  try {
    await deleteAgent.mutateAsync(deleteTarget.value.id)
    toast.add({ title: 'Agent deleted', color: 'success' })
  } catch (err: unknown) {
    const msg = getErrorMessage(err, 'Failed to delete agent.')
    toast.add({ title: 'Error', description: msg, color: 'error' })
  } finally {
    deleteTarget.value = null
  }
}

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

const toast = useToast()
const importMutation = useImportAgentMutation()
const showImportModal = ref(false)

async function handleImport(data: AgentExport) {
  try {
    const result = await importMutation.mutateAsync(data)
    showImportModal.value = false
    toast.add({ title: 'Agent imported', color: 'success' })
    await navigateTo(`/agents/${result.data.id}`)
  } catch (err: unknown) {
    toast.add({ title: 'Import failed', description: getErrorMessage(err, 'Could not import agent.'), color: 'error' })
  }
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
            icon="i-lucide-upload"
            color="neutral"
            variant="outline"
            size="sm"
            @click="showImportModal = true"
          >
            Import
          </UButton>
          <UButton
            to="/agents/new"
            size="sm"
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
        <UEmpty
          v-else-if="total === 0 && !hasFilters"
          icon="i-lucide-bot"
          title="No agents yet"
          description="Start from a template or create one from scratch."
          :actions="[
            { label: 'Browse Templates', to: '/agents/new', icon: 'i-lucide-layout-template' },
            { label: 'Start from Scratch', to: '/agents/new?scratch=1', icon: 'i-lucide-plus', variant: 'outline' as const, color: 'neutral' as const }
          ]"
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

      <CommonConfirmModal
        :open="!!deleteTarget"
        title="Delete Agent"
        :description="`Are you sure you want to delete ${deleteTarget?.name}? This action cannot be undone.`"
        confirm-label="Delete"
        :loading="deleteAgent.isPending.value"
        @close="deleteTarget = null"
        @confirm="confirmDelete"
      />

      <RunCreateModal
        v-model:open="showRunModal"
        :agent-id="runAgentId"
        @close="runAgentId = null"
      />

      <AgentImportModal
        :open="showImportModal"
        :loading="importMutation.isPending.value"
        @close="showImportModal = false"
        @submit="handleImport"
      />
    </template>
  </UDashboardPanel>
</template>
