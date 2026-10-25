<script setup lang="ts">
import { PAGE_SIZE_OPTIONS } from '~/utils/constants'
import type { AdminAgentOut } from '~/types/admin'

definePageMeta({ layout: 'admin', middleware: 'admin' })

const {
  filters, hasActiveFilters, clearFilters,
  sort, handleSort,
  page, pageSize, total, totalPages, rangeStart, rangeEnd,
  agents, isLoading
} = useAdminAgentList()

const {
  updatingAgentId, toggleActive, getDropdownItems,
  confirmOpen, pendingAction, executeConfirm, cancelConfirm, isPending
} = useAdminAgentActions()

const detailOpen = ref(false)
const selectedAgentId = ref<string | null>(null)

function viewAgentDetail(agent: AdminAgentOut) {
  selectedAgentId.value = agent.id
  detailOpen.value = true
}

function closeDetail() {
  detailOpen.value = false
  selectedAgentId.value = null
}
</script>

<template>
  <UDashboardPanel id="admin-agents">
    <template #header>
      <UDashboardNavbar title="Agent Moderation">
        <template #leading>
          <UDashboardSidebarCollapse />
        </template>
      </UDashboardNavbar>
    </template>

    <template #body>
      <div class="space-y-4">
        <!-- Filters -->
        <AdminAgentFilters
          v-model:search="filters.search"
          v-model:status="filters.status"
          v-model:visibility="filters.visibility"
          v-model:model="filters.model"
          v-model:owner-email="filters.ownerEmail"
          v-model:runs-min="filters.runsMin"
          v-model:runs-max="filters.runsMax"
          v-model:created-from="filters.createdFrom"
          v-model:created-to="filters.createdTo"
        />

        <!-- Info Bar -->
        <div class="flex items-center justify-between">
          <div class="flex items-center gap-2">
            <UBadge
              color="neutral"
              variant="subtle"
            >
              <UIcon
                name="i-lucide-bot"
                class="size-3.5 mr-1"
              />
              {{ formatNumber(total) }} agents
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
            aria-label="Agents per page"
            @update:model-value="pageSize = Number($event)"
          />
        </div>

        <!-- Table + Pagination -->
        <div class="rounded-xl border border-default bg-default overflow-hidden">
          <AdminAgentTable
            :agents="agents"
            :loading="isLoading"
            :sort-by="sort.by"
            :sort-order="sort.order"
            :updating-agent-id="updatingAgentId"
            :has-active-filters="hasActiveFilters"
            :get-dropdown-items="getDropdownItems"
            @sort="handleSort"
            @toggle-active="toggleActive"
            @view-detail="viewAgentDetail"
            @clear-filters="clearFilters"
          />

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

      <AdminAgentDetailModal
        :open="detailOpen"
        :agent-id="selectedAgentId"
        @close="closeDetail"
      />

      <CommonConfirmModal
        :open="confirmOpen"
        :title="pendingAction?.title ?? ''"
        :description="pendingAction?.description ?? ''"
        :subtitle="pendingAction?.subtitle"
        :confirm-label="pendingAction?.confirmLabel"
        :confirm-color="pendingAction?.confirmColor"
        :loading="isPending"
        @close="cancelConfirm"
        @confirm="executeConfirm"
      />
    </template>
  </UDashboardPanel>
</template>
