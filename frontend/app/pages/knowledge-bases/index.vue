<script setup lang="ts">
import type { KBOut, KBFilters } from '~/types/knowledge-base'

definePageMeta({ middleware: 'auth', keepalive: true })

const toast = useToast()

const filters = ref<KBFilters>({})
const queryFilters = computed(() => ({
  search: filters.value.search || undefined,
  sort: filters.value.sort || undefined,
  order: filters.value.order || undefined,
  has_documents: filters.value.has_documents
}))
const { data: kbsData, isLoading } = useKnowledgeBasesQuery(queryFilters)

const kbs = computed(() => kbsData.value?.data ?? [])
const deleteTarget = ref<KBOut | null>(null)
const deleteMutation = useDeleteKBMutation()

// A KB agents use: the first try says which (409), the second takes it off them.
const inUse = ref<{ agents: number, names: string[] } | null>(null)
async function confirmDelete() {
  if (!deleteTarget.value) return
  try {
    await deleteMutation.mutateAsync({ id: deleteTarget.value.id, detach: !!inUse.value })
    toast.add({ title: 'Knowledge base deleted', color: 'success' })
  } catch (err: unknown) {
    if (getErrorCode(err) === 'KB_IN_USE') {
      const d = (err as { data?: { detail?: { agents?: number, names?: string[] } } }).data?.detail
      inUse.value = { agents: d?.agents ?? 1, names: d?.names ?? [] }
      return
    }
    const msg = getErrorMessage(err, 'Failed to delete knowledge base.')
    toast.add({ title: 'Error', description: msg, color: 'error' })
  }
  deleteTarget.value = null
  inUse.value = null
}
const deleteText = computed(() => inUse.value
  ? `${inUse.value.agents} agent${inUse.value.agents === 1 ? ' uses' : 's use'} it${inUse.value.names.length ? ` (${inUse.value.names.join(', ')})` : ''}. Deleting it takes it off them, and their managers are told. Its documents are removed.`
  : `Delete ${deleteTarget.value?.name}? Its documents and passages are removed. This can't be undone.`)

const hasFilters = computed(() =>
  !!(filters.value.search || filters.value.sort !== undefined || filters.value.order !== undefined || filters.value.has_documents != null)
)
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
          >
            New KB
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
          <USkeleton class="h-9 w-full rounded-lg" />
          <div class="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 gap-4">
            <USkeleton
              v-for="i in 3"
              :key="i"
              class="h-36 rounded-lg"
            />
          </div>
        </div>

        <!-- Empty (no KBs at all) -->
        <UEmpty
          v-else-if="kbs.length === 0 && !hasFilters"
          icon="i-lucide-database"
          title="No knowledge bases yet"
          description="Upload documents to create a knowledge base for your agents to reference."
          :actions="[
            { label: 'Create Knowledge Base', to: '/knowledge-bases/new', icon: 'i-lucide-plus' }
          ]"
        />

        <!-- Content -->
        <template v-else>
          <KbFilterBar
            v-model="filters"
            :total="kbs.length"
          />

          <div
            v-if="kbs.length > 0"
            class="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 gap-4"
          >
            <KbCard
              v-for="kb in kbs"
              :key="kb.id"
              :kb="kb"
              @delete="deleteTarget = kbs.find(k => k.id === $event) ?? null"
            />
          </div>

          <!-- No results -->
          <div
            v-if="kbs.length === 0 && !isLoading"
            class="text-center py-12"
          >
            <UIcon
              name="i-lucide-search-x"
              class="w-10 h-10 text-muted mx-auto mb-3"
            />
            <p class="text-sm font-medium">
              No knowledge bases found
            </p>
            <UButton
              variant="outline"
              color="neutral"
              size="sm"
              class="mt-4"
              @click="filters = {}"
            >
              Clear all filters
            </UButton>
          </div>
        </template>
      </div>

      <CommonConfirmModal
        :open="!!deleteTarget"
        title="Delete Knowledge Base"
        :description="deleteText"
        :confirm-label="inUse ? `Take it off ${inUse.agents} agent${inUse.agents === 1 ? '' : 's'} and delete` : 'Delete'"
        :loading="deleteMutation.isPending.value"
        @close="deleteTarget = null; inUse = null"
        @confirm="confirmDelete"
      />
    </template>
  </UDashboardPanel>
</template>
