<script setup lang="ts">
import type { WorkflowOut } from '~/types/workflow'
import { useWorkflowsQuery, useDeleteWorkflowMutation } from '~/queries/useWorkflows'

definePageMeta({ middleware: 'auth', keepalive: true })

const toast = useToast()

const {
  data: workflowsData,
  isLoading,
  hasNextPage,
  isFetchingNextPage,
  fetchNextPage
} = useWorkflowsQuery()

const workflows = computed(() => workflowsData.value?.pages.flatMap(p => p.data) ?? [])
const total = computed(() => workflowsData.value?.pages[0]?.meta?.total ?? 0)

const deleteTarget = ref<WorkflowOut | null>(null)
const deleteWorkflow = useDeleteWorkflowMutation()

async function confirmDelete() {
  if (!deleteTarget.value) return
  try {
    await deleteWorkflow.mutateAsync(deleteTarget.value.id)
    toast.add({ title: 'Workflow deleted', color: 'success' })
  } catch {
    toast.add({ title: 'Failed to delete workflow', color: 'error' })
  } finally {
    deleteTarget.value = null
  }
}
</script>

<template>
  <UDashboardPanel id="workflows">
    <template #header>
      <UDashboardNavbar title="Workflows">
        <template #leading>
          <UDashboardSidebarCollapse />
        </template>
        <template #right>
          <UButton
            to="/workflows/new"
            icon="i-lucide-plus"
          >
            New Workflow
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
          <div class="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 gap-4">
            <USkeleton
              v-for="i in 3"
              :key="i"
              class="h-40 rounded-xl"
            />
          </div>
        </div>

        <!-- Empty -->
        <UEmpty
          v-else-if="total === 0"
          icon="i-lucide-workflow"
          title="No workflows yet"
          description="Chain multiple agents together to create powerful multi-step automations."
          :actions="[{ label: 'Create Workflow', to: '/workflows/new', icon: 'i-lucide-plus' }]"
        />

        <!-- Content -->
        <template v-else>
          <p class="text-sm text-muted">
            {{ total }} {{ total === 1 ? 'workflow' : 'workflows' }}
          </p>

          <div class="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 gap-4">
            <WorkflowCard
              v-for="wf in workflows"
              :key="wf.id"
              :workflow="wf"
              @delete="deleteTarget = workflows.find(w => w.id === $event) ?? null"
            />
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
        title="Delete Workflow"
        :description="`Are you sure you want to delete ${deleteTarget?.name}? This action cannot be undone.`"
        confirm-label="Delete"
        :loading="deleteWorkflow.isPending.value"
        @close="deleteTarget = null"
        @confirm="confirmDelete"
      />
    </template>
  </UDashboardPanel>
</template>
