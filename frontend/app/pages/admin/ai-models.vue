<script setup lang="ts">
import { PAGE_SIZE_OPTIONS, ADMIN_AI_MODEL_PROVIDER_OPTIONS, ADMIN_ACTIVE_STATUS_OPTIONS, ADMIN_AI_MODEL_COLUMNS } from '~/utils/constants'
import type { AdminAIModelOut } from '~/types/admin'

definePageMeta({ layout: 'admin', middleware: 'admin' })

const {
  filters, hasActiveFilters, clearFilters,
  page, pageSize, total, totalPages, rangeStart, rangeEnd,
  items, isLoading
} = useAdminAIModelList()

const detailOpen = ref(false)
const selectedModelId = ref<string | null>(null)

function viewModelDetail(model: AdminAIModelOut) {
  selectedModelId.value = model.id
  detailOpen.value = true
}

function closeDetail() {
  detailOpen.value = false
  selectedModelId.value = null
}
</script>

<template>
  <UDashboardPanel id="admin-ai-models">
    <template #header>
      <UDashboardNavbar title="AI Models">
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
            placeholder="Search models..."
            class="w-64"
            size="sm"
          />

          <USelect
            v-model="filters.provider"
            :items="ADMIN_AI_MODEL_PROVIDER_OPTIONS"
            value-key="value"
            class="w-40"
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
                name="i-lucide-brain"
                class="size-3.5 mr-1"
              />
              {{ formatNumber(total) }} models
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
            :columns="ADMIN_AI_MODEL_COLUMNS"
            :loading="isLoading"
          >
            <template #model-cell="{ row }">
              <div>
                <p class="font-medium text-sm">
                  {{ row.original.display_name || row.original.model_id }}
                </p>
                <p class="text-xs text-muted">
                  {{ row.original.model_id }}
                </p>
              </div>
            </template>

            <template #provider-cell="{ row }">
              <UBadge
                color="neutral"
                variant="subtle"
                size="sm"
              >
                {{ row.original.provider }}
              </UBadge>
            </template>

            <template #credit_cost-cell="{ row }">
              <span class="text-sm tabular-nums">{{ row.original.credit_cost }}</span>
            </template>

            <template #features-cell="{ row }">
              <div class="flex items-center gap-1">
                <UBadge
                  v-if="row.original.supports_tools"
                  color="info"
                  variant="subtle"
                  size="xs"
                >
                  Tools
                </UBadge>
                <UBadge
                  v-if="row.original.supports_vision"
                  color="success"
                  variant="subtle"
                  size="xs"
                >
                  Vision
                </UBadge>
                <UBadge
                  v-if="row.original.supports_streaming"
                  color="warning"
                  variant="subtle"
                  size="xs"
                >
                  Streaming
                </UBadge>
              </div>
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

            <template #actions-cell="{ row }">
              <UButton
                icon="i-lucide-eye"
                variant="ghost"
                size="xs"
                @click="viewModelDetail(row.original)"
              />
              <UButton
                :icon="row.original.is_active ? 'i-lucide-pause' : 'i-lucide-play'"
                variant="ghost"
                size="xs"
                :label="row.original.is_active ? 'Disable' : 'Enable'"
              />
            </template>

            <template #empty>
              <div class="text-center py-8 text-muted">
                <UIcon
                  name="i-lucide-brain"
                  class="size-8 mb-2 mx-auto opacity-50"
                />
                <p>No AI models found</p>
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

      <AdminAIModelDetailModal
        :open="detailOpen"
        :model-id="selectedModelId"
        @close="closeDetail"
      />
    </template>
  </UDashboardPanel>
</template>
