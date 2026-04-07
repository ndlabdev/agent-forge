<script setup lang="ts">
import type { AdminPlatformKeyOut } from '~/types/admin'
import { PAGE_SIZE_OPTIONS, ADMIN_ACTIVE_STATUS_OPTIONS, ADMIN_PLATFORM_KEY_COLUMNS, PLATFORM_KEY_MAX_VISIBLE_SCOPES } from '~/utils/constants'

definePageMeta({ layout: 'admin', middleware: 'admin' })

const {
  filters, hasActiveFilters, clearFilters,
  page, pageSize, total, totalPages, rangeStart, rangeEnd,
  items, isLoading
} = useAdminPlatformKeyList()

const detailOpen = ref(false)
const selectedKeyId = ref<string | null>(null)

function viewKeyDetail(item: AdminPlatformKeyOut) {
  selectedKeyId.value = item.id
  detailOpen.value = true
}
function closeDetail() {
  detailOpen.value = false
  selectedKeyId.value = null
}
</script>

<template>
  <UDashboardPanel id="admin-platform-keys">
    <template #header>
      <UDashboardNavbar title="Platform API Keys">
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
            placeholder="Search API keys..."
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
                name="i-lucide-key"
                class="size-3.5 mr-1"
              />
              {{ formatNumber(total) }} keys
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
            :columns="ADMIN_PLATFORM_KEY_COLUMNS"
            :loading="isLoading"
          >
            <template #name-cell="{ row }">
              <span class="font-medium text-sm">{{ row.original.name }}</span>
            </template>

            <template #key_prefix-cell="{ row }">
              <code class="text-xs bg-muted/50 px-1.5 py-0.5 rounded">{{ row.original.key_prefix }}...</code>
            </template>

            <template #scopes-cell="{ row }">
              <div class="flex items-center gap-1 flex-wrap max-w-xs">
                <UBadge
                  v-for="scope in (row.original.scopes ?? []).slice(0, PLATFORM_KEY_MAX_VISIBLE_SCOPES)"
                  :key="scope"
                  color="neutral"
                  variant="subtle"
                  size="xs"
                >
                  {{ scope }}
                </UBadge>
                <UBadge
                  v-if="(row.original.scopes ?? []).length > PLATFORM_KEY_MAX_VISIBLE_SCOPES"
                  color="neutral"
                  variant="subtle"
                  size="xs"
                >
                  +{{ row.original.scopes.length - PLATFORM_KEY_MAX_VISIBLE_SCOPES }}
                </UBadge>
              </div>
            </template>

            <template #status-cell="{ row }">
              <UBadge
                :color="row.original.is_active ? 'success' : 'neutral'"
                variant="subtle"
                size="sm"
              >
                {{ row.original.is_active ? 'Active' : 'Revoked' }}
              </UBadge>
            </template>

            <template #last_used-cell="{ row }">
              <span class="text-sm text-muted tabular-nums">
                {{ row.original.last_used_at ? formatDate(row.original.last_used_at) : 'Never' }}
              </span>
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
              <UButton icon="i-lucide-eye" variant="ghost" size="xs" @click="viewKeyDetail(row.original)" />
              <UButton
                v-if="row.original.is_active"
                icon="i-lucide-ban"
                variant="ghost"
                size="xs"
                color="error"
                label="Revoke"
              />
            </template>

            <template #empty>
              <div class="text-center py-8 text-muted">
                <UIcon
                  name="i-lucide-key"
                  class="size-8 mb-2 mx-auto opacity-50"
                />
                <p>No API keys found</p>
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

        <AdminPlatformKeyDetailModal
          :open="detailOpen"
          :key-id="selectedKeyId"
          @close="closeDetail"
        />
      </div>
    </template>
  </UDashboardPanel>
</template>
