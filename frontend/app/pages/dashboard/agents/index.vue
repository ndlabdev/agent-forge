<script setup lang="ts">
import type { AgentOut } from '~/types/api'

definePageMeta({ middleware: 'auth', layout: 'dashboard' })

const { $api } = useApi()
const toast = useToast()

const agents = ref<AgentOut[]>([])
const nextCursor = ref<string | null>(null)
const loadingMore = ref(false)

const { pending } = await useAsyncData('agents-list', async () => {
  const res = await $api<{ data: AgentOut[]; meta: { next_cursor: string | null } }>('/api/v1/agents?limit=20')
  agents.value = res.data
  nextCursor.value = res.meta.next_cursor
})

async function loadMore() {
  if (!nextCursor.value) return
  loadingMore.value = true
  try {
    const res = await $api<{ data: AgentOut[]; meta: { next_cursor: string | null } }>(
      `/api/v1/agents?limit=20&cursor=${nextCursor.value}`
    )
    agents.value.push(...res.data)
    nextCursor.value = res.meta.next_cursor
  } finally {
    loadingMore.value = false
  }
}

const deleteTarget = ref<AgentOut | null>(null)
const deleteLoading = ref(false)

async function confirmDelete() {
  if (!deleteTarget.value) return
  deleteLoading.value = true
  try {
    await $api(`/api/v1/agents/${deleteTarget.value.id}`, { method: 'DELETE' })
    agents.value = agents.value.filter(a => a.id !== deleteTarget.value!.id)
    toast.add({ title: 'Agent deleted', color: 'success' })
  } catch {
    toast.add({ title: 'Failed to delete agent', color: 'error' })
  } finally {
    deleteLoading.value = false
    deleteTarget.value = null
  }
}
</script>

<template>
  <div class="space-y-4">
    <div class="flex items-center justify-between">
      <p class="text-sm text-muted">{{ agents.length }} agent{{ agents.length !== 1 ? 's' : '' }}</p>
      <UButton to="/dashboard/agents/new" icon="i-lucide-plus">
        New Agent
      </UButton>
    </div>

    <div v-if="pending" class="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 gap-4">
      <USkeleton v-for="i in 3" :key="i" class="h-32 rounded-lg" />
    </div>

    <div v-else-if="agents.length === 0" class="flex flex-col items-center justify-center py-16 text-center">
      <UIcon name="i-lucide-bot" class="w-12 h-12 text-muted mb-3" />
      <h3 class="text-base font-medium">No agents yet</h3>
      <p class="text-sm text-muted mt-1">Create your first agent to get started.</p>
      <UButton to="/dashboard/agents/new" icon="i-lucide-plus" class="mt-4">
        Create Agent
      </UButton>
    </div>

    <div v-else class="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 gap-4">
      <AgentAgentCard
        v-for="agent in agents"
        :key="agent.id"
        :agent="agent"
        @delete="deleteTarget = agents.find(a => a.id === $event) ?? null"
      />
    </div>

    <div v-if="nextCursor" class="flex justify-center pt-2">
      <UButton color="neutral" variant="outline" :loading="loadingMore" @click="loadMore">
        Load more
      </UButton>
    </div>
  </div>

  <!-- Delete confirmation modal -->
  <UModal :open="!!deleteTarget" @close="deleteTarget = null">
    <template #content>
      <UCard>
        <template #header>
          <h3 class="text-base font-semibold">Delete Agent</h3>
        </template>
        <p class="text-sm text-muted">
          Are you sure you want to delete <strong>{{ deleteTarget?.name }}</strong>?
          This action cannot be undone.
        </p>
        <template #footer>
          <div class="flex justify-end gap-3">
            <UButton color="neutral" variant="outline" @click="deleteTarget = null">
              Cancel
            </UButton>
            <UButton color="error" :loading="deleteLoading" @click="confirmDelete">
              Delete
            </UButton>
          </div>
        </template>
      </UCard>
    </template>
  </UModal>
</template>
