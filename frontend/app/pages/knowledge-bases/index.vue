<script setup lang="ts">
import type { KBFilters } from '~/types/knowledge-base'
import { getErrorMessage } from '~/utils/error'

definePageMeta({ middleware: 'auth', keepalive: true })

// docs/KNOWLEDGE_BASES_UI_PLAN.md §3.1 — like Custom Tools and MCP Servers.
const { org } = useOrgRole()

const search = ref('')
const searched = refDebounced(search, 300)
const sort = ref<NonNullable<KBFilters['sort']>>('created_at')
const SORTS = [
  { label: 'Newest first', value: 'created_at' },
  { label: 'Name', value: 'name' },
  { label: 'Most documents', value: 'total_documents' },
  { label: 'Largest', value: 'total_size_bytes' }
]
const filters = computed<KBFilters>(() => ({
  search: searched.value.trim() || undefined,
  sort: sort.value,
  order: sort.value === 'name' ? 'asc' : 'desc'
}))
const { data, isLoading, isError, error, refetch } = useKnowledgeBasesQuery(filters)

const scope = ref<'all' | 'mine' | 'org'>('all')
const scopeItems = computed(() => [
  { label: 'All', value: 'all' },
  { label: 'Mine', value: 'mine' },
  { label: org.value?.name ?? 'Organization', value: 'org' }
])
const all = computed(() => data.value?.data ?? [])
const kbs = computed(() => all.value.filter(k => scope.value === 'all' || (scope.value === 'org') === !!k.org_id))
const filtered = computed(() => !!filters.value.search || scope.value !== 'all')

function clearFilters() {
  search.value = ''
  scope.value = 'all'
}
</script>

<template>
  <UDashboardPanel id="knowledge-bases">
    <template #header>
      <UDashboardNavbar title="Knowledge Bases">
        <template #leading>
          <UDashboardSidebarCollapse />
        </template>
        <template #right>
          <UButton
            to="/knowledge-bases/new"
            icon="i-lucide-plus"
            label="New knowledge base"
            size="sm"
            class="primary-aa"
          />
        </template>
      </UDashboardNavbar>
    </template>

    <template #body>
      <div class="primary-aa space-y-5">
        <p class="text-sm text-toned max-w-3xl">
          Documents your agents read before answering — and cite. They are searched by meaning and by exact words, and only passages that match well are used.
        </p>
        <div class="flex flex-wrap items-center gap-2">
          <UInput
            v-model="search"
            icon="i-lucide-search"
            placeholder="Search knowledge bases"
            aria-label="Search knowledge bases"
            class="w-full sm:w-64"
          />
          <USelect
            v-model="sort"
            :items="SORTS"
            aria-label="Sort by"
            class="w-44"
          />
          <UTabs
            v-if="org"
            v-model="scope"
            :items="scopeItems"
            :content="false"
            size="sm"
            aria-label="Whose knowledge bases"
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
          title="Couldn't load your knowledge bases"
          :description="getErrorMessage(error, '')"
          :actions="[{ label: 'Try again', color: 'neutral', variant: 'outline', onClick: () => { refetch() } }]"
        />
        <UEmpty
          v-else-if="!all.length && !filtered"
          icon="i-lucide-database"
          title="No knowledge bases yet"
          description="Add your help articles, policies or product docs — your agents read them before answering, and cite them."
          :actions="[{ label: 'New knowledge base', icon: 'i-lucide-plus', to: '/knowledge-bases/new' }]"
        />
        <div
          v-else-if="!kbs.length"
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
          <KbCard
            v-for="k in kbs"
            :key="k.id"
            :kb="k"
            :org-name="org?.name"
          />
        </div>
      </div>
    </template>
  </UDashboardPanel>
</template>
