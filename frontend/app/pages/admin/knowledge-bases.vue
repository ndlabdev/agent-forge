<script setup lang="ts">
import { PAGE_SIZE_OPTIONS, ADMIN_ACTIVE_STATUS_OPTIONS, ADMIN_KB_COLUMNS } from '~/utils/constants'
import type { AdminKBOut } from '~/types/admin'

definePageMeta({ layout: 'admin', middleware: 'admin' })

const {
  filters, hasActiveFilters, clearFilters,
  page, pageSize, total, totalPages, rangeStart, rangeEnd,
  items, isLoading
} = useAdminKBList()

const detailOpen = ref(false)
const selectedKBId = ref<string | null>(null)

function viewKBDetail(kb: AdminKBOut) {
  selectedKBId.value = kb.id
  detailOpen.value = true
}

function closeDetail() {
  detailOpen.value = false
  selectedKBId.value = null
}
</script>

<template>
  <UDashboardPanel id="admin-knowledge-bases">
    <template #header>
      <UDashboardNavbar title="Knowledge Bases">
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
            placeholder="Search knowledge bases..."
            class="w-64"
            size="sm"
          />

          <USelect
            v-model="filters.isActive"
            :items="ADMIN_ACTIVE_STATUS_OPTIONS"
            value-key="value"
            aria-label="Status"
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
                name="i-lucide-book-open"
                class="size-3.5 mr-1"
              />
              {{ formatNumber(total) }} knowledge bases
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
            aria-label="Rows per page"
            class="w-32"
            size="sm"
            @update:model-value="pageSize = Number($event)"
          />
        </div>

        <!-- Table + Pagination -->
        <div class="rounded-xl border border-default bg-default overflow-hidden">
          <UTable
            :data="items"
            :columns="ADMIN_KB_COLUMNS"
            :loading="isLoading"
          >
            <template #name-cell="{ row }">
              <span class="font-medium text-sm">{{ row.original.name }}</span>
            </template>

            <template #documents-cell="{ row }">
              <span class="text-sm tabular-nums">{{ row.original.total_documents ?? 0 }} ready</span>
              <span
                v-if="row.original.documents_processing"
                class="text-xs text-toned tabular-nums"
              > · {{ row.original.documents_processing }} processing</span>
              <UBadge
                v-if="row.original.documents_failed"
                color="error"
                variant="outline"
                class="ml-1.5"
              >
                {{ row.original.documents_failed }} failed
              </UBadge>
            </template>

            <template #size-cell="{ row }">
              <span class="text-sm text-muted tabular-nums">{{ row.original.total_size_bytes ? formatFileSize(row.original.total_size_bytes) : '—' }}</span>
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
                {{ row.original.created_at ? formatDate(row.original.created_at) : '' }}
              </span>
            </template>

            <template #actions-cell="{ row }">
              <UButton
                icon="i-lucide-eye"
                variant="ghost"
                size="xs"
                :aria-label="`View ${row.original.name}`"
                @click="viewKBDetail(row.original)"
              />
            </template>

            <template #empty>
              <div class="text-center py-8 text-muted">
                <UIcon
                  name="i-lucide-book-open"
                  class="size-8 mb-2 mx-auto opacity-50"
                />
                <p>No knowledge bases found</p>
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

      <AdminKBDetailModal
        :open="detailOpen"
        :kb-id="selectedKBId"
        @close="closeDetail"
      />
    </template>
  </UDashboardPanel>
</template>
