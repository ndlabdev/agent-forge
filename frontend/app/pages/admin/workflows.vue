<script setup lang="ts">
import { PAGE_SIZE_OPTIONS, ADMIN_ACTIVE_STATUS_OPTIONS, ADMIN_WORKFLOW_COLUMNS } from '~/utils/constants'
import type { AdminWorkflowOut } from '~/types/admin'

definePageMeta({ layout: 'admin', middleware: 'admin' })

const {
  filters, hasActiveFilters, clearFilters,
  page, pageSize, total, totalPages, rangeStart, rangeEnd,
  items, isLoading
} = useAdminWorkflowList()

const detailOpen = ref(false)
const selectedWorkflowId = ref<string | null>(null)

function viewWorkflowDetail(workflow: AdminWorkflowOut) {
  selectedWorkflowId.value = workflow.id
  detailOpen.value = true
}

function closeDetail() {
  detailOpen.value = false
  selectedWorkflowId.value = null
}
</script>

<template>
  <UDashboardPanel id="admin-workflows">
    <template #header>
      <UDashboardNavbar title="Workflows">
        <template #leading>
          <UDashboardSidebarCollapse />
        </template>
      </UDashboardNavbar>
    </template>

    <template #body>
      <div class="space-y-4">
        <!-- Filters -->
        <div class="flex flex-wrap items-center gap-3">
          <UInput
            v-model="filters.search"
            icon="i-lucide-search"
            placeholder="Search workflows..."
            class="w-64"
            size="sm"
          />

          <USelect
            v-model="filters.isActive"
            :items="ADMIN_ACTIVE_STATUS_OPTIONS"
            value-key="value"
            class="w-36"
            size="sm"
          />

          <UInput
            v-model="filters.ownerEmail"
            icon="i-lucide-mail"
            placeholder="Owner email..."
            class="w-56"
            size="sm"
          />

          <UButton
            v-if="hasActiveFilters"
            label="Clear"
            variant="ghost"
            size="sm"
            icon="i-lucide-x"
            @click="clearFilters"
          />
        </div>

        <!-- Info Bar -->
        <div class="flex items-center justify-between">
          <div class="flex items-center gap-2">
            <UBadge
              color="neutral"
              variant="subtle"
            >
              <UIcon
                name="i-lucide-git-branch"
                class="size-3.5 mr-1"
              />
              {{ formatNumber(total) }} workflows
            </UBadge>
            <span
              v-if="totalPages > 1"
              class="text-xs text-muted"
            >
              Page {{ page }} of {{ totalPages }}
            </span>
          </div>

          <USelect
            :model-value="pageSize"
            :items="PAGE_SIZE_OPTIONS"
            value-key="value"
            class="w-32"
            size="sm"
            @update:model-value="pageSize = Number($event)"
          />
        </div>

        <!-- Table + Pagination -->
        <div class="rounded-xl border border-default bg-default overflow-hidden">
          <UTable
            :data="items"
            :columns="ADMIN_WORKFLOW_COLUMNS"
            :loading="isLoading"
          >
            <template #name-cell="{ row }">
              <span class="font-medium text-sm">{{ row.original.name }}</span>
            </template>

            <template #steps-cell="{ row }">
              <UBadge
                color="neutral"
                variant="subtle"
                size="sm"
              >
                {{ row.original.step_count ?? 0 }} steps
              </UBadge>
            </template>

            <template #owner-cell="{ row }">
              <span class="text-sm text-muted">{{ row.original.owner_email }}</span>
            </template>

            <template #status-cell="{ row }">
              <UBadge
                :color="row.original.is_active ? 'success' : 'neutral'"
                variant="subtle"
                size="sm"
              >
                {{ row.original.is_active ? 'Active' : 'Inactive' }}
              </UBadge>
            </template>

            <template #created_at-cell="{ row }">
              <span class="text-sm text-muted tabular-nums">
                {{ formatDate(row.original.created_at) }}
              </span>
            </template>

            <template #actions-cell="{ row }">
              <UButton
                icon="i-lucide-eye"
                variant="ghost"
                size="xs"
                @click="viewWorkflowDetail(row.original)"
              />
            </template>

            <template #empty>
              <div class="text-center py-8 text-muted">
                <UIcon
                  name="i-lucide-git-branch"
                  class="size-8 mb-2 mx-auto opacity-50"
                />
                <p>No workflows found</p>
                <UButton
                  v-if="hasActiveFilters"
                  label="Clear filters"
                  variant="link"
                  size="sm"
                  @click="clearFilters"
                />
              </div>
            </template>
          </UTable>

          <div
            v-if="total > 0"
            class="flex items-center justify-between px-4 py-3 border-t border-default"
          >
            <p class="text-xs text-muted tabular-nums">
              {{ rangeStart }}–{{ rangeEnd }} of {{ formatNumber(total) }}
            </p>

            <UPagination
              v-if="totalPages > 1"
              v-model:page="page"
              :total="total"
              :items-per-page="pageSize"
              size="sm"
            />
          </div>
        </div>
      </div>
      <AdminWorkflowDetailModal
        :open="detailOpen"
        :workflow-id="selectedWorkflowId"
        @close="closeDetail"
      />
    </template>
  </UDashboardPanel>
</template>
