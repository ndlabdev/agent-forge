<script setup lang="ts">
import { PAGE_SIZE_OPTIONS } from '~/utils/constants'
import type { AdminChatSessionOut } from '~/types/admin'

definePageMeta({ layout: 'admin', middleware: 'admin' })

const {
  filters, hasActiveFilters, clearFilters,
  sort, handleSort,
  page, pageSize, total, totalPages, rangeStart, rangeEnd,
  sessions, isLoading
} = useAdminChatSessionList()

const detailOpen = ref(false)
const selectedSessionId = ref<string | null>(null)

function viewSessionDetail(session: AdminChatSessionOut) {
  selectedSessionId.value = session.id
  detailOpen.value = true
}

function closeDetail() {
  detailOpen.value = false
  selectedSessionId.value = null
}
</script>

<template>
  <UDashboardPanel id="admin-chat-sessions">
    <template #header>
      <UDashboardNavbar title="Chat Sessions">
        <template #leading>
          <UDashboardSidebarCollapse />
        </template>
      </UDashboardNavbar>
    </template>

    <template #body>
      <div class="space-y-4">
        <!-- Filters -->
        <AdminChatSessionFilters
          v-model:search="filters.search"
          v-model:owner-email="filters.ownerEmail"
          v-model:agent-id="filters.agentId"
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
                name="i-lucide-message-square-text"
                class="size-3.5 mr-1"
              />
              {{ formatNumber(total) }} sessions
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
          <AdminChatSessionTable
            :sessions="sessions"
            :loading="isLoading"
            :sort-by="sort.by"
            :sort-order="sort.order"
            :has-active-filters="hasActiveFilters"
            @sort="handleSort"
            @view-detail="viewSessionDetail"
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

      <AdminChatSessionDetailModal
        :open="detailOpen"
        :session-id="selectedSessionId"
        @close="closeDetail"
      />
    </template>
  </UDashboardPanel>
</template>
