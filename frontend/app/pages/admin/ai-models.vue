<script setup lang="ts">
import {
  PAGE_SIZE_OPTIONS,
  ADMIN_AI_MODEL_PROVIDER_OPTIONS,
  ADMIN_AI_MODEL_STATUS_OPTIONS,
  ADMIN_AI_MODEL_COLUMNS
} from '~/utils/constants'
import {
  useAdminTriggerHealthCheckMutation,
  useAdminTriggerCatalogPollMutation,
  useAdminLifecycleEventsQuery
} from '~/queries/useAdmin'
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

// Manual lifecycle triggers
const toast = useToast()
const healthCheck = useAdminTriggerHealthCheckMutation()
const catalogPoll = useAdminTriggerCatalogPollMutation()
const eventsQuery = useAdminLifecycleEventsQuery(30)
const showEvents = ref(false)

async function runHealthCheck() {
  try {
    const res = await healthCheck.mutateAsync()
    toast.add({
      title: 'Health check complete',
      description: `Deprecated ${res.data?.deprecated ?? 0} model(s).`,
      color: 'success'
    })
  } catch (err) {
    toast.add({ title: 'Error', description: getErrorMessage(err), color: 'error' })
  }
}

async function runCatalogPoll() {
  try {
    const res = await catalogPoll.mutateAsync()
    toast.add({
      title: 'Catalog poll complete',
      description: `Discovered ${res.data?.new_models ?? 0} new model(s).`,
      color: 'success'
    })
  } catch (err) {
    toast.add({ title: 'Error', description: getErrorMessage(err), color: 'error' })
  }
}

function severityColor(sev: string): 'success' | 'warning' | 'error' | 'neutral' {
  if (sev === 'error') return 'error'
  if (sev === 'warning') return 'warning'
  return 'neutral'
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
        <!-- Lifecycle controls -->
        <div class="rounded-xl border border-default bg-default p-3 flex flex-wrap items-center gap-2">
          <div class="flex flex-col">
            <span class="text-sm font-medium">Provider catalog sync</span>
            <span class="text-xs text-muted">
              Daily check + weekly poll run automatically. Trigger manually here.
            </span>
          </div>
          <div class="grow" />
          <UButton
            icon="i-lucide-stethoscope"
            size="sm"
            variant="outline"
            color="neutral"
            :loading="healthCheck.isPending.value"
            @click="runHealthCheck"
          >
            Run health check
          </UButton>
          <UButton
            icon="i-lucide-refresh-cw"
            size="sm"
            variant="outline"
            color="neutral"
            :loading="catalogPoll.isPending.value"
            @click="runCatalogPoll"
          >
            Poll catalog
          </UButton>
          <UButton
            :icon="showEvents ? 'i-lucide-chevron-up' : 'i-lucide-history'"
            size="sm"
            variant="ghost"
            color="neutral"
            @click="showEvents = !showEvents"
          >
            {{ showEvents ? 'Hide log' : 'Event log' }}
          </UButton>
        </div>

        <div
          v-if="showEvents"
          class="rounded-xl border border-default bg-default p-3 space-y-2"
        >
          <div
            v-if="eventsQuery.isLoading.value"
            class="text-sm text-muted"
          >
            Loading events…
          </div>
          <div
            v-else-if="!(eventsQuery.data.value?.data?.length)"
            class="text-sm text-muted"
          >
            No lifecycle events yet.
          </div>
          <div
            v-for="ev in eventsQuery.data.value?.data ?? []"
            :key="ev.id"
            class="flex items-start gap-2 text-sm border-b border-default last:border-0 pb-2 last:pb-0"
          >
            <UBadge
              :color="severityColor(ev.severity)"
              variant="subtle"
              size="xs"
              class="mt-0.5 shrink-0"
            >
              {{ ev.event_type }}
            </UBadge>
            <div class="min-w-0 flex-1">
              <div class="text-xs text-muted">
                <span v-if="ev.provider">{{ ev.provider }}</span>
                <span v-if="ev.model_id"> · {{ ev.model_id }}</span>
                <span v-if="ev.created_at"> · {{ formatTimeAgo(ev.created_at) }}</span>
              </div>
              <pre
                v-if="ev.details"
                class="text-xs text-muted bg-muted/30 rounded px-2 py-1 mt-1 overflow-x-auto"
              >{{ JSON.stringify(ev.details, null, 0) }}</pre>
            </div>
          </div>
        </div>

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
            :items="ADMIN_AI_MODEL_STATUS_OPTIONS"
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
              <div class="flex items-center gap-1">
                <UBadge
                  v-if="row.original.needs_pricing"
                  color="warning"
                  variant="subtle"
                  size="sm"
                  title="Auto-discovered by catalog poll — set credit_cost and pricing before activating"
                >
                  <UIcon
                    name="i-lucide-tag"
                    class="size-3 mr-0.5"
                  />
                  Needs pricing
                </UBadge>
                <UBadge
                  v-else-if="!row.original.is_active"
                  color="error"
                  variant="subtle"
                  size="sm"
                  title="Provider no longer lists this model — likely deprecated upstream"
                >
                  <UIcon
                    name="i-lucide-circle-x"
                    class="size-3 mr-0.5"
                  />
                  Deprecated
                </UBadge>
                <UBadge
                  v-else
                  color="success"
                  variant="subtle"
                  size="sm"
                >
                  Active
                </UBadge>
              </div>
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
