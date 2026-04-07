<script setup lang="ts">
import type { AdminReviewOut } from '~/types/admin'
import { PAGE_SIZE_OPTIONS, ADMIN_REVIEW_RATING_OPTIONS, ADMIN_REVIEW_COLUMNS, REVIEW_MAX_STARS } from '~/utils/constants'

definePageMeta({ layout: 'admin', middleware: 'admin' })

const {
  filters, hasActiveFilters, clearFilters,
  page, pageSize, total, totalPages, rangeStart, rangeEnd,
  items, isLoading
} = useAdminReviewList()

const detailOpen = ref(false)
const selectedReviewId = ref<string | null>(null)

function viewReviewDetail(item: AdminReviewOut) {
  selectedReviewId.value = item.id
  detailOpen.value = true
}
function closeDetail() {
  detailOpen.value = false
  selectedReviewId.value = null
}
</script>

<template>
  <UDashboardPanel id="admin-marketplace">
    <template #header>
      <UDashboardNavbar title="Marketplace Reviews">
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
            placeholder="Search reviews..."
            class="w-64"
            size="sm"
          />

          <USelect
            v-model="filters.rating"
            :items="ADMIN_REVIEW_RATING_OPTIONS"
            value-key="value"
            class="w-36"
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
                name="i-lucide-store"
                class="size-3.5 mr-1"
              />
              {{ formatNumber(total) }} reviews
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
            :columns="ADMIN_REVIEW_COLUMNS"
            :loading="isLoading"
          >
            <template #agent-cell="{ row }">
              <span class="font-medium text-sm">{{ row.original.agent_name ?? row.original.agent_id }}</span>
            </template>

            <template #user-cell="{ row }">
              <span class="text-sm text-muted">{{ row.original.user_email }}</span>
            </template>

            <template #rating-cell="{ row }">
              <div class="flex items-center gap-0.5">
                <UIcon
                  v-for="star in REVIEW_MAX_STARS"
                  :key="star"
                  name="i-lucide-star"
                  class="size-3.5"
                  :class="star <= row.original.rating ? 'text-amber-400' : 'text-muted/30'"
                />
              </div>
            </template>

            <template #comment-cell="{ row }">
              <p class="text-sm text-muted max-w-xs truncate">
                {{ row.original.comment || '—' }}
              </p>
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
                @click="viewReviewDetail(row.original)"
              />
              <UButton
                icon="i-lucide-trash-2"
                variant="ghost"
                size="xs"
                color="error"
              />
            </template>

            <template #empty>
              <div class="text-center py-8 text-muted">
                <UIcon
                  name="i-lucide-store"
                  class="size-8 mb-2 mx-auto opacity-50"
                />
                <p>No reviews found</p>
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

      <AdminReviewDetailModal
        :open="detailOpen"
        :review-id="selectedReviewId"
        @close="closeDetail"
      />
    </template>
  </UDashboardPanel>
</template>
