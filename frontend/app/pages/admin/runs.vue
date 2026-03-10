<script setup lang="ts">
import { useAdminRunsQuery } from '~/queries/useAdmin'
import { formatDateTimeShort, formatDuration } from '~/utils/formatters'
import { STATUS_LABELS, STATUS_ICONS, MODEL_LABELS } from '~/utils/constants'

definePageMeta({ layout: 'admin', middleware: 'admin' })

const statusFilter = ref<string | undefined>()

const params = computed(() => ({
  ...(statusFilter.value ? { status: statusFilter.value } : {})
}))

const { data, isLoading, hasNextPage, fetchNextPage, isFetchingNextPage } = useAdminRunsQuery(params)
const runs = computed(() => data.value?.pages.flatMap(p => p.data) ?? [])
const total = computed(() => data.value?.pages[0]?.meta?.total ?? 0)

const statusOptions = [
  { label: 'All Status', value: undefined },
  { label: 'Success', value: 'success' },
  { label: 'Error', value: 'error' },
  { label: 'Running', value: 'running' },
  { label: 'Timeout', value: 'timeout' }
]

type BadgeColor = 'error' | 'primary' | 'secondary' | 'success' | 'info' | 'warning' | 'neutral'

function statusColor(s: string): BadgeColor {
  const map: Record<string, BadgeColor> = {
    success: 'success', error: 'error', timeout: 'warning', running: 'info', pending: 'neutral'
  }
  return map[s] || 'neutral'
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
      <div class="max-w-5xl space-y-4">
        <div class="flex items-center gap-3">
          <USelect
            :model-value="statusFilter"
            :items="statusOptions"
            value-key="value"
            placeholder="Status"
            size="sm"
            class="w-36"
            @update:model-value="statusFilter = $event"
          />
          <UBadge
            v-if="total"
            color="neutral"
            variant="subtle"
            size="sm"
          >
            {{ total }} runs
          </UBadge>
        </div>

        <div
          v-if="isLoading"
          class="space-y-2"
        >
          <USkeleton
            v-for="i in 8"
            :key="i"
            class="h-14 rounded-xl"
          />
        </div>

        <div
          v-else-if="runs.length"
          class="rounded-xl border border-default bg-default divide-y divide-default overflow-hidden"
        >
          <div
            v-for="run in runs"
            :key="run.id"
            class="flex items-center gap-3 px-4 py-3 sm:px-5"
          >
            <div class="flex items-center justify-center size-8 rounded-lg bg-muted/50 shrink-0">
              <UIcon
                :name="STATUS_ICONS[run.status] || 'i-lucide-circle-dashed'"
                class="size-4"
              />
            </div>

            <div class="flex-1 min-w-0">
              <div class="flex items-center gap-2 flex-wrap">
                <span class="text-xs font-mono truncate max-w-64">
                  {{ run.task || 'No task' }}
                </span>
                <UBadge
                  :color="statusColor(run.status)"
                  variant="subtle"
                  size="xs"
                >
                  {{ STATUS_LABELS[run.status] || run.status }}
                </UBadge>
                <UBadge
                  v-if="run.model_used"
                  color="neutral"
                  variant="subtle"
                  size="xs"
                >
                  {{ MODEL_LABELS[run.model_used] || run.model_used }}
                </UBadge>
              </div>
              <div class="flex items-center gap-2 mt-0.5 text-xs text-muted flex-wrap">
                <span>{{ run.owner_email }}</span>
                <span>&middot;</span>
                <span>{{ run.credits_used }} credits</span>
                <span>&middot;</span>
                <span>{{ formatDuration(run.duration_ms) }}</span>
                <span>&middot;</span>
                <span>{{ formatDateTimeShort(run.created_at) }}</span>
              </div>
            </div>
          </div>
        </div>

        <div
          v-else
          class="rounded-xl border border-dashed border-default p-8 text-center"
        >
          <UIcon
            name="i-lucide-play-circle"
            class="size-8 text-muted mx-auto"
          />
          <p class="text-sm font-medium mt-3">
            No runs found
          </p>
        </div>

        <div
          v-if="hasNextPage"
          class="flex justify-center"
        >
          <UButton
            label="Load more"
            icon="i-lucide-chevron-down"
            variant="ghost"
            color="neutral"
            :loading="isFetchingNextPage"
            @click="fetchNextPage()"
          />
        </div>
      </div>
    </template>
  </UDashboardPanel>
</template>
