<script setup lang="ts">
import type { AdminABTestOut } from '~/types/admin'
import { PAGE_SIZE_OPTIONS, AB_TEST_STATUS_COLORS, ADMIN_AB_TEST_STATUS_OPTIONS, ADMIN_AB_TEST_COLUMNS } from '~/utils/constants'

definePageMeta({ layout: 'admin', middleware: 'admin' })

const {
  filters, hasActiveFilters, clearFilters,
  page, pageSize, total, totalPages, rangeStart, rangeEnd,
  items, isLoading
} = useAdminABTestList()

const detailOpen = ref(false)
const selectedTestId = ref<string | null>(null)

function viewTestDetail(item: AdminABTestOut) {
  selectedTestId.value = item.id
  detailOpen.value = true
}
function closeDetail() {
  detailOpen.value = false
  selectedTestId.value = null
}
</script>

<template>
  <UDashboardPanel id="admin-ab-tests">
    <template #header>
      <UDashboardNavbar title="A/B Tests">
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
            placeholder="Search A/B tests..."
            class="w-64"
            size="sm"
          />

          <USelect
            v-model="filters.status"
            :items="ADMIN_AB_TEST_STATUS_OPTIONS"
            value-key="value"
            class="w-40"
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
                name="i-lucide-flask-conical"
                class="size-3.5 mr-1"
              />
              {{ formatNumber(total) }} tests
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
            :columns="ADMIN_AB_TEST_COLUMNS"
            :loading="isLoading"
          >
            <template #name-cell="{ row }">
              <span class="font-medium text-sm">{{ row.original.name }}</span>
            </template>

            <template #agent-cell="{ row }">
              <span class="text-sm text-muted">{{ row.original.agent_name ?? row.original.agent_id }}</span>
            </template>

            <template #status-cell="{ row }">
              <UBadge
                :color="AB_TEST_STATUS_COLORS[row.original.status] ?? 'neutral'"
                variant="subtle"
                size="sm"
              >
                {{ row.original.status }}
              </UBadge>
            </template>

            <template #variants-cell="{ row }">
              <UBadge
                color="neutral"
                variant="subtle"
                size="sm"
              >
                {{ row.original.variant_count ?? 0 }} variants
              </UBadge>
            </template>

            <template #owner-cell="{ row }">
              <span class="text-sm text-muted">{{ row.original.owner_email }}</span>
            </template>

            <template #created_at-cell="{ row }">
              <span class="text-sm text-muted tabular-nums">
                {{ formatDate(row.original.created_at) }}
              </span>
            </template>

            <template #actions-cell="{ row }">
              <UButton icon="i-lucide-eye" variant="ghost" size="xs" @click="viewTestDetail(row.original)" />
            </template>

            <template #empty>
              <div class="text-center py-8 text-muted">
                <UIcon
                  name="i-lucide-flask-conical"
                  class="size-8 mb-2 mx-auto opacity-50"
                />
                <p>No A/B tests found</p>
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

      <AdminABTestDetailModal
        :open="detailOpen"
        :test-id="selectedTestId"
        @close="closeDetail"
      />
    </template>
  </UDashboardPanel>
</template>
