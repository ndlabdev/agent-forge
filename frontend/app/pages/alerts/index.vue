<script setup lang="ts">
import type { AlertRuleOut } from '~/types/alert'
import { useAlertRulesQuery, useAlertEventsQuery, useAlertStatsQuery, useDeleteAlertRuleMutation, useUpdateAlertRuleMutation } from '~/queries/useAlerts'
import { useUserQuery } from '~/queries/useUser'

definePageMeta({ middleware: 'auth' })

const toast = useToast()

// ── Tier gate ───────────────────────────────────────────────
const { data: userData } = useUserQuery()
const userTier = computed(() => userData.value?.data?.tier ?? 'free')
const tierBlocked = computed(() => userTier.value === 'free')

const { data: rulesData, isLoading: rulesLoading } = useAlertRulesQuery()
const { data: statsData } = useAlertStatsQuery()

const deleteRule = useDeleteAlertRuleMutation()
const toggleRule = useUpdateAlertRuleMutation()

const rules = computed(() => rulesData.value?.data ?? [])
const stats = computed(() => statsData.value?.data ?? null)

const activeTab = ref('rules')
const tabs = [
  { label: 'Rules', value: 'rules', icon: 'i-lucide-shield-check' },
  { label: 'History', value: 'history', icon: 'i-lucide-history' }
]

// Defer events query until History tab is first opened
const historyOpened = ref(false)
watch(activeTab, (tab) => {
  if (tab === 'history') historyOpened.value = true
})

const {
  data: eventsData,
  isLoading: eventsLoading,
  hasNextPage,
  isFetchingNextPage,
  fetchNextPage
} = useAlertEventsQuery(historyOpened)
const events = computed(() => eventsData.value?.pages.flatMap(p => p.data) ?? [])

const deleteTarget = ref<AlertRuleOut | null>(null)

async function onDelete() {
  if (!deleteTarget.value) return
  try {
    await deleteRule.mutateAsync(deleteTarget.value.id)
    toast.add({ title: 'Alert rule deleted', color: 'success' })
  } catch (err: unknown) {
    const msg = getErrorMessage(err, 'Failed to delete rule.')
    toast.add({ title: 'Error', description: msg, color: 'error' })
  } finally {
    deleteTarget.value = null
  }
}

async function onToggle(rule: AlertRuleOut) {
  try {
    await toggleRule.mutateAsync({ id: rule.id, data: { is_active: !rule.is_active } })
    toast.add({ title: rule.is_active ? 'Rule paused' : 'Rule activated', color: 'success' })
  } catch (err: unknown) {
    const msg = getErrorMessage(err, 'Failed to toggle rule.')
    toast.add({ title: 'Error', description: msg, color: 'error' })
  }
}
</script>

<template>
  <UDashboardPanel id="alerts">
    <template #header>
      <UDashboardNavbar title="Alerts">
        <template #leading>
          <UDashboardSidebarCollapse />
        </template>
        <template #right>
          <UButton
            to="/alerts/new"
            icon="i-lucide-plus"
            size="sm"
          >
            New Rule
          </UButton>
        </template>
      </UDashboardNavbar>
    </template>

    <template #body>
      <!-- Tier gate: Pro+ required -->
      <div
        v-if="tierBlocked"
        class="flex flex-col items-center justify-center gap-3 rounded-xl border border-default bg-muted/20 p-8 text-center"
      >
        <UIcon
          name="i-lucide-lock"
          class="size-8 text-muted"
        />
        <div>
          <p class="text-sm font-semibold">
            Upgrade to Pro
          </p>
          <p class="text-xs text-muted mt-1">
            Set up monitoring rules to track agent performance and get alerts.
          </p>
        </div>
        <UButton
          to="/settings/billing"
          size="sm"
          color="primary"
        >
          View Plans
        </UButton>
      </div>

      <template v-else>
        <!-- Stats -->
        <div
          v-if="stats"
          class="grid grid-cols-1 sm:grid-cols-3 gap-3 sm:gap-4 mb-6"
        >
          <div class="rounded-xl border border-default bg-default p-4 transition-shadow hover:shadow-sm">
            <div class="flex items-center gap-3">
              <div class="flex items-center justify-center size-10 rounded-xl bg-emerald-100 dark:bg-emerald-900/30 shrink-0">
                <UIcon
                  name="i-lucide-shield-check"
                  class="size-5 text-emerald-600 dark:text-emerald-400"
                />
              </div>
              <div>
                <p class="text-2xl font-bold tabular-nums">
                  {{ stats.active_rules }}
                </p>
                <p class="text-xs text-muted">
                  Active Rules
                </p>
              </div>
            </div>
          </div>

          <div class="rounded-xl border border-default bg-default p-4 transition-shadow hover:shadow-sm">
            <div class="flex items-center gap-3">
              <div class="flex items-center justify-center size-10 rounded-xl bg-blue-100 dark:bg-blue-900/30 shrink-0">
                <UIcon
                  name="i-lucide-list"
                  class="size-5 text-blue-600 dark:text-blue-400"
                />
              </div>
              <div>
                <p class="text-2xl font-bold tabular-nums">
                  {{ stats.total_rules }}
                </p>
                <p class="text-xs text-muted">
                  Total Rules
                </p>
              </div>
            </div>
          </div>

          <div class="rounded-xl border border-default bg-default p-4 transition-shadow hover:shadow-sm">
            <div class="flex items-center gap-3">
              <div class="flex items-center justify-center size-10 rounded-xl bg-amber-100 dark:bg-amber-900/30 shrink-0">
                <UIcon
                  name="i-lucide-bell-ring"
                  class="size-5 text-amber-600 dark:text-amber-400"
                />
              </div>
              <div>
                <p class="text-2xl font-bold tabular-nums">
                  {{ stats.events_24h }}
                </p>
                <p class="text-xs text-muted">
                  Alerts (24h)
                </p>
              </div>
            </div>
          </div>
        </div>

        <!-- Tabs -->
        <div class="flex items-center gap-1 rounded-lg border border-default p-1 w-fit mb-6">
          <UButton
            v-for="tab in tabs"
            :key="tab.value"
            :icon="tab.icon"
            :variant="activeTab === tab.value ? 'soft' : 'ghost'"
            :color="activeTab === tab.value ? 'primary' : 'neutral'"
            size="xs"
            @click="activeTab = tab.value"
          >
            {{ tab.label }}
          </UButton>
        </div>

        <!-- Rules Tab -->
        <div v-show="activeTab === 'rules'">
          <div
            v-if="rulesLoading"
            class="space-y-3"
          >
            <USkeleton
              v-for="i in 3"
              :key="i"
              class="h-24 rounded-xl"
            />
          </div>

          <UEmpty
            v-else-if="rules.length === 0"
            icon="i-lucide-shield-check"
            title="No alert rules yet"
            description="Create your first alert rule to get notified when agents need attention."
            :actions="[
              { label: 'Create Rule', to: '/alerts/new', icon: 'i-lucide-plus' }
            ]"
          />

          <div
            v-else
            class="rounded-xl border border-default overflow-hidden divide-y divide-default"
          >
            <AlertRuleCard
              v-for="rule in rules"
              :key="rule.id"
              :rule="rule"
              @toggle="onToggle(rule)"
              @delete="deleteTarget = rule"
            />
          </div>
        </div>

        <!-- History Tab -->
        <div v-if="activeTab === 'history'">
          <div
            v-if="eventsLoading"
            class="space-y-3"
          >
            <USkeleton
              v-for="i in 5"
              :key="i"
              class="h-18 rounded-xl"
            />
          </div>

          <UEmpty
            v-else-if="events.length === 0"
            icon="i-lucide-history"
            title="No alert events yet"
            description="Alert events will appear here when your rules are triggered."
          />

          <template v-else>
            <div class="space-y-3">
              <AlertEventCard
                v-for="event in events"
                :key="event.id"
                :event="event"
              />
            </div>

            <div
              v-if="hasNextPage"
              class="flex justify-center pt-4"
            >
              <UButton
                variant="soft"
                color="neutral"
                size="sm"
                :loading="isFetchingNextPage"
                icon="i-lucide-chevrons-down"
                @click="fetchNextPage()"
              >
                Load more
              </UButton>
            </div>
          </template>
        </div>

        <!-- Delete confirmation -->
        <CommonConfirmModal
          :open="!!deleteTarget"
          title="Delete Alert Rule"
          :description="`Are you sure you want to delete &quot;${deleteTarget?.name}&quot;? This will also delete all associated alert history.`"
          confirm-label="Delete"
          confirm-color="error"
          :loading="deleteRule.isPending.value"
          @close="deleteTarget = null"
          @confirm="onDelete"
        />
      </template>
    </template>
  </UDashboardPanel>
</template>
