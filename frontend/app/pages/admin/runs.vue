<script setup lang="ts">
import { PAGE_SIZE_OPTIONS } from '~/utils/constants'
import type { AdminRunOut } from '~/types/admin'

definePageMeta({ layout: 'admin', middleware: 'admin' })

const {
  filters, hasActiveFilters, clearFilters,
  sort, handleSort,
  page, pageSize, total, totalPages, rangeStart, rangeEnd,
  runs, isLoading
} = useAdminRunList()

const detailOpen = ref(false)
const selectedRunId = ref<string | null>(null)

function viewRunDetail(run: AdminRunOut) {
  selectedRunId.value = run.id
  detailOpen.value = true
}

function closeDetail() {
  detailOpen.value = false
  selectedRunId.value = null
}
</script>

<template>
  <UDashboardPanel id="admin-runs">
    <template #header>
      <UDashboardNavbar title="Run Monitoring">
        <template #leading>
          <UDashboardSidebarCollapse />
        </template>
      </UDashboardNavbar>
    </template>

    <template #body>
      <div class="space-y-4">
        <!-- Filters -->
        <AdminRunFilters
          v-model:search="filters.search"
          v-model:status="filters.status"
          v-model:model="filters.model"
          v-model:owner-email="filters.ownerEmail"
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
                name="i-lucide-play-circle"
                class="size-3.5 mr-1"
              />
              {{ formatNumber(total) }} runs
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
          <AdminRunTable
            :runs="runs"
            :loading="isLoading"
            :sort-by="sort.by"
            :sort-order="sort.order"
            :has-active-filters="hasActiveFilters"
            @sort="handleSort"
            @view-detail="viewRunDetail"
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

      <AdminRunDetailModal
        :open="detailOpen"
        :run-id="selectedRunId"
        @close="closeDetail"
      />
    </template>
  </UDashboardPanel>
</template>
