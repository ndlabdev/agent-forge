<script setup lang="ts">
import { useAuditLogsQuery } from '~/queries/useAuditLogs'

definePageMeta({ middleware: 'auth' })

const { data, isLoading, hasNextPage, fetchNextPage, isFetchingNextPage } = useAuditLogsQuery()

const entries = computed(() => data.value?.pages.flatMap(p => p.data) ?? [])
const total = computed(() => data.value?.pages[0]?.meta?.total ?? 0)

const ACTION_LABELS: Record<string, { label: string; icon: string; color: string }> = {
  login: { label: 'Login', icon: 'i-lucide-log-in', color: 'text-emerald-500' },
  register: { label: 'Registration', icon: 'i-lucide-user-plus', color: 'text-blue-500' },
  password_changed: { label: 'Password Changed', icon: 'i-lucide-key', color: 'text-amber-500' },
  sessions_revoked: { label: 'Sessions Revoked', icon: 'i-lucide-shield-off', color: 'text-red-500' },
  account_deleted: { label: 'Account Deleted', icon: 'i-lucide-user-x', color: 'text-red-500' },
  oauth_login: { label: 'OAuth Login', icon: 'i-lucide-log-in', color: 'text-emerald-500' }
}

function getActionInfo(action: string) {
  return ACTION_LABELS[action] ?? { label: action, icon: 'i-lucide-activity', color: 'text-muted' }
}

function formatDate(dateStr: string) {
  return new Date(dateStr).toLocaleString('en-US', {
    month: 'short',
    day: 'numeric',
    year: 'numeric',
    hour: '2-digit',
    minute: '2-digit'
  })
}

function formatUserAgent(ua: string | null) {
  if (!ua) return null
  // Extract browser name from user agent
  const match = ua.match(/(Chrome|Firefox|Safari|Edge|Opera)\/[\d.]+/)
  return match ? match[0] : ua.slice(0, 50)
}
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
        <div class="px-1">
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
                :name="getActionInfo(entry.action).icon"
                class="size-4.5"
                :class="getActionInfo(entry.action).color"
              />
            </div>
            <div class="flex-1 min-w-0">
              <p class="text-sm font-medium">
                {{ getActionInfo(entry.action).label }}
              </p>
              <div class="flex items-center gap-2 mt-0.5 flex-wrap">
                <span class="text-xs text-muted">
                  {{ formatDate(entry.created_at) }}
                </span>
                <template v-if="entry.ip_address">
                  <span class="text-xs text-muted">&middot;</span>
                  <span class="text-xs text-muted font-mono">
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
