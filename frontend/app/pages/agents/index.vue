<script setup lang="ts">
import type { AgentOut, AgentExport, AgentFilters } from '~/types/agent'
import { useDeletedAgentsQuery, useDuplicateAgentMutation } from '~/queries/useAgents'
import { getErrorMessage } from '~/utils/error'

definePageMeta({ middleware: 'auth', keepalive: true })

// docs/AGENTS_UI_PLAN.md §3.1 — filters in the URL, recently used first (Q6).
const route = useRoute()
const router = useRouter()
const { org } = useOrgRole()
const toast = useToast()

const SORTS = new Set(['recent', 'newest', 'name', 'runs'])
function fromQuery(): AgentFilters {
  const one = (k: string) => {
    const v = route.query[k]
    return typeof v === 'string' && v ? v.slice(0, 200) : undefined
  }
  const sort = one('sort')
  return {
    search: one('q'), model: one('model'), tool: one('tool'), space: one('space'),
    sort: (sort && SORTS.has(sort) ? sort : 'recent') as AgentFilters['sort']
  }
}
function toQuery(f: AgentFilters) {
  const q: Record<string, string> = {}
  if (f.search) q.q = f.search
  if (f.model) q.model = f.model
  if (f.tool) q.tool = f.tool
  if (f.space) q.space = f.space
  if (f.sort && f.sort !== 'recent') q.sort = f.sort
  if (route.query.view === 'deleted' || route.query.view === 'map') q.view = route.query.view
  return q
}
const filters = ref<AgentFilters>(fromQuery())
watch(filters, (f) => {
  const q = toQuery(f)
  if (JSON.stringify(q) !== JSON.stringify(toQuery(fromQuery()))) router.replace({ query: q })
}, { deep: true })
watch(() => route.query, () => {
  const next = fromQuery()
  if (JSON.stringify(next) !== JSON.stringify(filters.value)) filters.value = next
})

// Recently deleted (docs/AGENTS_UI_PLAN.md §7): ?view=deleted.
const showTrash = computed(() => route.query.view === 'deleted')
// List or Team map (docs/features/multi-agent.md §5), in the URL like the trash.
const showMap = computed(() => route.query.view === 'map')
function setMap(on: boolean) {
  const { view: _, ...rest } = route.query
  router.replace({ query: on ? { ...rest, view: 'map' } : rest })
}
function setTrash(on: boolean) {
  const { view: _, ...rest } = route.query
  router.replace({ query: on ? { ...rest, view: 'deleted' } : rest })
}
const trashQ = useDeletedAgentsQuery()
const trashCount = computed(() => trashQ.data.value?.data.length ?? 0)

const {
  data: agentsData, isLoading, isError, error, refetch, hasNextPage, isFetchingNextPage, fetchNextPage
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

const duplicate = useDuplicateAgentMutation()
async function onDuplicate(a: AgentOut) {
  try {
    const res = await duplicate.mutateAsync(a.id)
    toast.add({ title: `${res.data.name} made`, description: 'Its settings and knowledge — not its memory, runs or schedules.', color: 'success' })
    await navigateTo(`/agents/${res.data.id}#config`)
  } catch (err: unknown) {
    toast.add({ title: 'Couldn\'t duplicate it', description: getErrorMessage(err, ''), color: 'error' })
  }
}

const hasFilters = computed(() =>
  !!(filters.value.search || filters.value.model || filters.value.tool || filters.value.space)
)
function clearFilters() {
  filters.value = { sort: filters.value.sort }
}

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
      <AppNavbar title="Agents">
        <template #leading>
          <UDashboardSidebarCollapse />
        </template>
        <template #right>
          <UButton
            icon="i-lucide-upload"
            color="neutral"
            variant="outline"
            size="sm"
            label="Import"
            @click="showImportModal = true"
          />
          <UButton
            to="/agents/new"
            size="sm"
            icon="i-lucide-plus"
            class="primary-aa"
            label="New agent"
          />
        </template>
      </AppNavbar>
    </template>

    <template #body>
      <div class="primary-aa space-y-5">
        <!-- Recently deleted -->
        <template v-if="showTrash">
          <UButton
            icon="i-lucide-arrow-left"
            color="neutral"
            variant="ghost"
            size="sm"
            label="Agents"
            class="-ml-2"
            @click="setTrash(false)"
          />
          <h2 class="text-lg font-semibold">
            Recently deleted
          </h2>
          <AgentTrashList />
        </template>

        <template v-else>
          <p class="text-sm text-toned max-w-3xl">
            Your agents: each one has instructions, a model and tools, and can read your knowledge bases. Run one, chat with it, or put it to work on a schedule, a webhook or your website.
          </p>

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
            title="Couldn't load your agents"
            :description="getErrorMessage(error, '')"
            :actions="[{ label: 'Try again', color: 'neutral', variant: 'outline', onClick: () => { refetch() } }]"
          />

          <UEmpty
            v-else-if="total === 0 && !hasFilters"
            icon="i-lucide-bot"
            title="No agents yet"
            description="Start from a tested agent in the Gallery, or make one from scratch."
            :actions="[
              { label: 'New agent', to: '/agents/new', icon: 'i-lucide-plus' },
              { label: 'Start from scratch', to: '/agents/new?scratch=1', variant: 'outline' as const, color: 'neutral' as const }
            ]"
          />

          <template v-else>
            <UFieldGroup size="sm">
              <UButton
                icon="i-lucide-layout-grid"
                label="List"
                :color="showMap ? 'neutral' : 'primary'"
                :variant="showMap ? 'outline' : 'solid'"
                :aria-pressed="!showMap"
                @click="setMap(false)"
              />
              <UButton
                icon="i-lucide-network"
                label="Team map"
                :color="showMap ? 'primary' : 'neutral'"
                :variant="showMap ? 'solid' : 'outline'"
                :aria-pressed="showMap"
                data-testid="agents-team-map"
                @click="setMap(true)"
              />
            </UFieldGroup>
            <AgentTeamMap
              v-if="showMap"
              @list="setMap(false)"
            />
          </template>

          <template v-if="!showTrash && !isLoading && !isError && !(total === 0 && !hasFilters) && !showMap">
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
                :org-name="org?.name"
                @run="openRunModal"
                @duplicate="onDuplicate"
                @delete="deleteTarget = $event"
              />
            </div>

            <div
              v-else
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
              v-if="hasNextPage"
              class="flex justify-center pt-2"
            >
              <UButton
                variant="outline"
                color="neutral"
                :loading="isFetchingNextPage"
                icon="i-lucide-chevrons-down"
                label="Load more"
                @click="fetchNextPage()"
              />
            </div>
          </template>

          <div
            v-if="trashCount"
            class="pt-2"
          >
            <UButton
              variant="link"
              color="neutral"
              icon="i-lucide-trash-2"
              :label="`Recently deleted (${trashCount})`"
              data-testid="agents-trash-link"
              @click="setTrash(true)"
            />
          </div>
        </template>
      </div>

      <AgentDeleteModal
        :agent="deleteTarget"
        @close="deleteTarget = null"
        @deleted="trashQ.refetch()"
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
