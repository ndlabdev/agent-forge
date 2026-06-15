<script setup lang="ts">
import { useAuditLogsQuery } from '~/queries/useAuditLogs'
import { getAuditActionInfo, AUDIT_ACTION_FILTER_OPTIONS, AUDIT_ACTION_ALL } from '~/utils/constants'
import { formatDateTimeFull, formatUserAgent } from '~/utils/formatters'

definePageMeta({ middleware: 'auth' })

const actionFilter = ref<string>(AUDIT_ACTION_ALL)
const { data, isLoading, hasNextPage, fetchNextPage, isFetchingNextPage } = useAuditLogsQuery(
  () => (actionFilter.value === AUDIT_ACTION_ALL ? undefined : actionFilter.value)
)

const entries = computed(() => data.value?.pages.flatMap(p => p.data) ?? [])
const total = computed(() => data.value?.pages[0]?.meta?.total ?? 0)
</script>

<template>
  <UDashboardPanel id="audit-log">
    <template #header>
      <UDashboardNavbar title="Audit Log">
        <template #leading>
          <UDashboardSidebarCollapse />
        </template>
        <template #right>
          <UButton
            to="/settings"
            icon="i-lucide-arrow-left"
            color="neutral"
            variant="ghost"
            size="sm"
          >
            Settings
          </UButton>
        </template>
      </UDashboardNavbar>
    </template>

    <template #body>
      <div class="max-w-3xl space-y-6">
        <!-- Header -->
        <div class="flex items-start justify-between gap-3 px-1">
          <div>
            <div class="flex items-center gap-2">
              <h2 class="text-sm font-semibold">
                Security Events
              </h2>
              <UBadge
                v-if="total"
                color="neutral"
                variant="subtle"
                size="xs"
              >
                {{ total }}
              </UBadge>
            </div>
            <p class="text-xs text-muted mt-0.5">
              A record of security-related actions on your account
            </p>
          </div>
          <USelect
            v-model="actionFilter"
            :items="AUDIT_ACTION_FILTER_OPTIONS"
            value-key="value"
            label-key="label"
            size="sm"
            class="w-44 shrink-0"
          />
        </div>

        <!-- Loading -->
        <div
          v-if="isLoading"
          class="space-y-3"
        >
          <USkeleton
            v-for="i in 5"
            :key="i"
            class="h-16 rounded-xl"
          />
        </div>

        <!-- Entries -->
        <div
          v-else-if="entries.length"
          class="rounded-xl border border-default bg-default divide-y divide-default overflow-hidden"
        >
          <div
            v-for="entry in entries"
            :key="entry.id"
            class="flex items-center gap-3.5 px-5 py-3.5"
          >
            <div class="flex items-center justify-center size-9 rounded-lg bg-muted/50 shrink-0">
              <UIcon
                :name="getAuditActionInfo(entry.action).icon"
                class="size-4.5"
                :class="getAuditActionInfo(entry.action).color"
              />
            </div>
            <div class="flex-1 min-w-0">
              <p class="text-sm font-medium">
                {{ getAuditActionInfo(entry.action).label }}
              </p>
              <div class="flex items-center gap-2 mt-0.5 flex-wrap">
                <span class="text-xs text-muted">
                  {{ formatDateTimeFull(entry.created_at) }}
                </span>
                <template v-if="entry.ip_address">
                  <span class="text-xs text-muted">&middot;</span>
                  <span class="text-xs text-muted">
                    {{ entry.ip_address }}
                  </span>
                </template>
                <template v-if="formatUserAgent(entry.user_agent)">
                  <span class="text-xs text-muted">&middot;</span>
                  <span class="text-xs text-muted">
                    {{ formatUserAgent(entry.user_agent) }}
                  </span>
                </template>
              </div>
            </div>
          </div>
        </div>

        <!-- Empty State -->
        <div
          v-else
          class="rounded-xl border border-dashed border-default p-8 text-center"
        >
          <div class="flex items-center justify-center size-12 rounded-xl bg-muted/50 mx-auto">
            <UIcon
              name="i-lucide-shield"
              class="size-6 text-muted"
            />
          </div>
          <p class="text-sm font-medium mt-4">
            No security events yet
          </p>
          <p class="text-xs text-muted mt-1">
            Actions like login, password changes, and session revocations will appear here.
          </p>
        </div>

        <!-- Load More -->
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
