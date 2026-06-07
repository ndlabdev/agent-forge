<script setup lang="ts">
import { PAGE_SIZE_OPTIONS, ADMIN_RUN_STATUS_OPTIONS, ADMIN_WORKFLOW_RUN_COLUMNS, STATUS_LABELS } from '~/utils/constants'
import type { AdminWorkflowRunOut } from '~/types/admin'
import type { BadgeColor } from '~/types/ui'

definePageMeta({ layout: 'admin', middleware: 'admin' })

const {
  filters, hasActiveFilters, clearFilters,
  page, pageSize, total, totalPages,
  items, isLoading
} = useAdminWorkflowRunList()

const detailOpen = ref(false)
const selectedRunId = ref<string | null>(null)

function viewDetail(run: AdminWorkflowRunOut) {
  selectedRunId.value = run.id
  detailOpen.value = true
}

function closeDetail() {
  detailOpen.value = false
  selectedRunId.value = null
}

const STATUS_BADGE_COLORS: Record<string, BadgeColor> = {
  success: 'success',
  error: 'error',
  timeout: 'warning',
  running: 'info',
  pending: 'neutral'
}
</script>

<template>
  <UDashboardPanel id="admin-workflow-runs">
    <template #header>
      <UDashboardNavbar title="Workflow Runs">
        <template #leading>
          <UDashboardSidebarCollapse />
        </template>
      </UDashboardNavbar>
    </template>

    <template #body>
      <div class="space-y-4">
        <!-- Filters -->
        <div class="flex flex-wrap items-center gap-3">
          <USelect
            v-model="filters.status"
            :items="ADMIN_RUN_STATUS_OPTIONS"
            value-key="value"
            placeholder="Status"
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

        <!-- Info bar -->
        <div class="flex items-center justify-between">
          <div class="flex items-center gap-2">
            <UBadge
              color="neutral"
              variant="subtle"
            >
              <UIcon
                name="i-lucide-workflow"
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

        <!-- Table -->
        <div class="rounded-xl border border-default bg-default overflow-hidden">
          <UTable
            :data="items"
            :columns="ADMIN_WORKFLOW_RUN_COLUMNS"
            :loading="isLoading"
          >
            <template #workflow-cell="{ row }">
              <span class="font-medium text-sm">{{ row.original.workflow_name || '—' }}</span>
            </template>
            <template #status-cell="{ row }">
              <UBadge
                :color="STATUS_BADGE_COLORS[row.original.status] || 'neutral'"
                variant="subtle"
                size="sm"
              >
                {{ STATUS_LABELS[row.original.status] || row.original.status }}
              </UBadge>
            </template>
            <template #progress-cell="{ row }">
              <span class="text-sm text-muted tabular-nums">
                {{ row.original.current_step }} / {{ row.original.total_steps }}
              </span>
            </template>
            <template #credits-cell="{ row }">
              <span class="text-sm tabular-nums">{{ row.original.total_credits_used }}</span>
            </template>
            <template #owner-cell="{ row }">
              <span class="text-sm text-muted">{{ row.original.owner_email }}</span>
            </template>
            <template #created_at-cell="{ row }">
              <span class="text-sm text-muted tabular-nums">{{ formatDate(row.original.created_at) }}</span>
            </template>
            <template #actions-cell="{ row }">
              <UButton
                icon="i-lucide-eye"
                variant="ghost"
                size="xs"
                @click="viewDetail(row.original)"
              />
            </template>
            <template #empty>
              <div class="text-center py-8 text-muted">
                <UIcon
                  name="i-lucide-workflow"
                  class="size-8 mx-auto mb-2 opacity-50"
                />
                <p class="text-sm">
                  No workflow runs found
                </p>
              </div>
            </template>
          </UTable>
        </div>

        <div
          v-if="totalPages > 1"
          class="flex justify-center"
        >
          <UPagination
            v-model:page="page"
            :total="total"
            :items-per-page="pageSize"
          />
        </div>
      </div>
    </template>

    <AdminWorkflowRunDetailModal
      :open="detailOpen"
      :run-id="selectedRunId"
      @close="closeDetail"
    />
  </UDashboardPanel>
</template>
