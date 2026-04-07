<script setup lang="ts">
import { PAGE_SIZE_OPTIONS } from '~/utils/constants'
import type { AdminUserOut } from '~/types/admin'

definePageMeta({ layout: 'admin', middleware: 'admin' })

const {
  filters, hasActiveFilters, clearFilters,
  sort, handleSort,
  page, pageSize, total, totalPages, rangeStart, rangeEnd,
  users, isLoading
} = useAdminUserList()

const {
  updatingUserId, toggleActive, getDropdownItems,
  confirmOpen, pendingAction, executeConfirm, cancelConfirm, isPending
} = useAdminUserActions()

const detailOpen = ref(false)
const selectedUserId = ref<string | null>(null)

function viewUserDetail(user: AdminUserOut) {
  selectedUserId.value = user.id
  detailOpen.value = true
}

function closeDetail() {
  detailOpen.value = false
  selectedUserId.value = null
}
</script>

<template>
  <UDashboardPanel id="admin-users">
    <template #header>
      <UDashboardNavbar title="User Management">
        <template #leading>
          <UDashboardSidebarCollapse />
        </template>
      </UDashboardNavbar>
    </template>

    <template #body>
      <div class="space-y-4">
        <!-- Filters -->
        <AdminUserFilters
          v-model:search="filters.search"
          v-model:tier="filters.tier"
          v-model:status="filters.status"
          v-model:role="filters.role"
          v-model:provider="filters.provider"
          v-model:verified="filters.verified"
          v-model:has-login="filters.hasLogin"
          v-model:credits-min="filters.creditsMin"
          v-model:credits-max="filters.creditsMax"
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
                name="i-lucide-users"
                class="size-3.5 mr-1"
              />
              {{ formatNumber(total) }} users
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
          <AdminUserTable
            :users="users"
            :loading="isLoading"
            :sort-by="sort.by"
            :sort-order="sort.order"
            :updating-user-id="updatingUserId"
            :has-active-filters="hasActiveFilters"
            :get-dropdown-items="getDropdownItems"
            @sort="handleSort"
            @toggle-active="toggleActive"
            @clear-filters="clearFilters"
            @view-detail="viewUserDetail"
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

      <AdminUserDetailModal
        :open="detailOpen"
        :user-id="selectedUserId"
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
