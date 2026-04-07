<script setup lang="ts">
import { PAGE_SIZE_OPTIONS } from '~/utils/constants'
import type { AdminToolOut } from '~/types/admin'

definePageMeta({ layout: 'admin', middleware: 'admin' })

const {
  filters, hasActiveFilters, clearFilters,
  sort, handleSort,
  page, pageSize, total, totalPages, rangeStart, rangeEnd,
  tools, isLoading
} = useAdminToolList()

const {
  togglingToolId, toggleActive,
  confirmOpen, pendingAction, executeConfirm, cancelConfirm, isPending
} = useAdminToolActions()

const detailOpen = ref(false)
const selectedToolId = ref<string | null>(null)

function viewToolDetail(tool: AdminToolOut) {
  selectedToolId.value = tool.id
  detailOpen.value = true
}

function closeDetail() {
  detailOpen.value = false
  selectedToolId.value = null
}
</script>

<template>
  <UDashboardPanel id="admin-tools">
    <template #header>
      <UDashboardNavbar title="Tool Management">
        <template #leading>
          <UDashboardSidebarCollapse />
        </template>
      </UDashboardNavbar>
    </template>

    <template #body>
      <div class="space-y-4">
        <!-- Filters -->
        <AdminToolFilters
          v-model:search="filters.search"
          v-model:category="filters.category"
          v-model:status="filters.status"
        />

        <!-- Info Bar -->
        <div class="flex items-center justify-between">
          <div class="flex items-center gap-2">
            <UBadge
              color="neutral"
              variant="subtle"
            >
              <UIcon
                name="i-lucide-wrench"
                class="size-3.5 mr-1"
              />
              {{ formatNumber(total) }} tools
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
          <AdminToolTable
            :tools="tools"
            :loading="isLoading"
            :sort-by="sort.by"
            :sort-order="sort.order"
            :toggling-tool-id="togglingToolId"
            :has-active-filters="hasActiveFilters"
            @sort="handleSort"
            @toggle-active="toggleActive"
            @view-detail="viewToolDetail"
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

      <AdminToolDetailModal
        :open="detailOpen"
        :tool-id="selectedToolId"
        @close="closeDetail"
      />

      <CommonConfirmModal
        :open="confirmOpen"
        :title="pendingAction?.title ?? ''"
        :description="pendingAction?.description ?? ''"
        :confirm-label="pendingAction?.confirmLabel"
        :confirm-color="pendingAction?.confirmColor"
        :loading="isPending"
        @close="cancelConfirm"
        @confirm="executeConfirm"
      />
    </template>
  </UDashboardPanel>
</template>
