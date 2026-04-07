<script setup lang="ts">
import type { AdminAlertRuleOut } from '~/types/admin'
import { PAGE_SIZE_OPTIONS, ALERT_METRIC_LABELS, ALERT_OPERATOR_LABELS, ADMIN_ACTIVE_STATUS_OPTIONS, ADMIN_ALERT_METRIC_OPTIONS, ADMIN_ALERT_RULE_COLUMNS } from '~/utils/constants'

definePageMeta({ layout: 'admin', middleware: 'admin' })

const {
  filters, hasActiveFilters, clearFilters,
  page, pageSize, total, totalPages, rangeStart, rangeEnd,
  items, isLoading
} = useAdminAlertRuleList()

const detailOpen = ref(false)
const selectedRuleId = ref<string | null>(null)

function viewRuleDetail(item: AdminAlertRuleOut) {
  selectedRuleId.value = item.id
  detailOpen.value = true
}
function closeDetail() {
  detailOpen.value = false
  selectedRuleId.value = null
}
</script>

<template>
  <UDashboardPanel id="admin-alert-rules">
    <template #header>
      <UDashboardNavbar title="Alert Rules">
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
            placeholder="Search alert rules..."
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

          <USelect
            v-model="filters.metric"
            :items="ADMIN_ALERT_METRIC_OPTIONS"
            value-key="value"
            class="w-44"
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
                name="i-lucide-bell"
                class="size-3.5 mr-1"
              />
              {{ formatNumber(total) }} rules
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
            :columns="ADMIN_ALERT_RULE_COLUMNS"
            :loading="isLoading"
          >
            <template #name-cell="{ row }">
              <span class="font-medium text-sm">{{ row.original.name }}</span>
            </template>

            <template #metric-cell="{ row }">
              <UBadge
                color="neutral"
                variant="subtle"
                size="sm"
              >
                {{ ALERT_METRIC_LABELS[row.original.metric] ?? row.original.metric }}
              </UBadge>
            </template>

            <template #operator-cell="{ row }">
              <span class="text-sm">
                {{ ALERT_OPERATOR_LABELS[row.original.operator] ?? row.original.operator }}
              </span>
            </template>

            <template #threshold-cell="{ row }">
              <span class="text-sm tabular-nums">{{ row.original.threshold }}</span>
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

            <template #owner-cell="{ row }">
              <span class="text-sm text-muted">{{ row.original.owner_email }}</span>
            </template>

            <template #created_at-cell="{ row }">
              <span class="text-sm text-muted tabular-nums">
                {{ formatDate(row.original.created_at) }}
              </span>
            </template>

            <template #actions-cell="{ row }">
              <UButton icon="i-lucide-eye" variant="ghost" size="xs" @click="viewRuleDetail(row.original)" />
            </template>

            <template #empty>
              <div class="text-center py-8 text-muted">
                <UIcon
                  name="i-lucide-bell"
                  class="size-8 mb-2 mx-auto opacity-50"
                />
                <p>No alert rules found</p>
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

        <AdminAlertRuleDetailModal
          :open="detailOpen"
          :rule-id="selectedRuleId"
          @close="closeDetail"
        />
      </div>
    </template>
  </UDashboardPanel>
</template>
