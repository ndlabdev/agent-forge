<script setup lang="ts">
import { PAGE_SIZE_OPTIONS } from '~/utils/constants'
import type { AdminOrgOut } from '~/types/admin'

definePageMeta({ layout: 'admin', middleware: 'admin' })

const {
  filters, hasActiveFilters, clearFilters,
  sort, handleSort,
  page, pageSize, total, totalPages, rangeStart, rangeEnd,
  orgs, isLoading
} = useAdminOrgList()

const {
  updatingOrgId, toggleActive, getDropdownItems,
  confirmOpen, pendingAction, executeConfirm, cancelConfirm, isPending
} = useAdminOrgActions()

const detailOpen = ref(false)
const selectedOrgId = ref<string | null>(null)

function viewOrgDetail(org: AdminOrgOut) {
  selectedOrgId.value = org.id
  detailOpen.value = true
}

function closeDetail() {
  detailOpen.value = false
  selectedOrgId.value = null
}
</script>

<template>
  <UDashboardPanel id="admin-orgs">
    <template #header>
      <UDashboardNavbar title="Organizations">
        <template #leading>
          <UDashboardSidebarCollapse />
        </template>
      </UDashboardNavbar>
    </template>

    <template #body>
      <div class="space-y-4">
        <!-- Filters -->
        <AdminOrgFilters
          v-model:search="filters.search"
          v-model:status="filters.status"
          v-model:tier="filters.tier"
          v-model:owner-email="filters.ownerEmail"
          v-model:credits-min="filters.creditsMin"
          v-model:credits-max="filters.creditsMax"
          v-model:members-min="filters.membersMin"
          v-model:members-max="filters.membersMax"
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
                name="i-lucide-building-2"
                class="size-3.5 mr-1"
              />
              {{ formatNumber(total) }} organizations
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
          <AdminOrgTable
            :orgs="orgs"
            :loading="isLoading"
            :sort-by="sort.by"
            :sort-order="sort.order"
            :updating-org-id="updatingOrgId"
            :has-active-filters="hasActiveFilters"
            :get-dropdown-items="getDropdownItems"
            @sort="handleSort"
            @toggle-active="toggleActive"
            @view-detail="viewOrgDetail"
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

      <AdminOrgDetailModal
        :open="detailOpen"
        :org-id="selectedOrgId"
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
