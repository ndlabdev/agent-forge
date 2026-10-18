<script setup lang="ts">
import { useCurrentOrgQuery, useOrgUsageQuery } from '~/queries/useOrg'

definePageMeta({ middleware: 'auth' })

// What the organization's credits went on — by person, by agent, by day
// (backend core/org_usage). Its owner and admins see everyone's; anyone else, their own.
const { data: orgData } = useCurrentOrgQuery()
const org = computed(() => orgData.value?.data ?? null)
const days = ref(30)
const { data, isLoading } = useOrgUsageQuery(days, computed(() => !!org.value))
const usage = computed(() => data.value?.data ?? null)
const periods = [{ label: 'Last 7 days', value: 7 }, { label: 'Last 30 days', value: 30 }, { label: 'Last 90 days', value: 90 }]

const top = computed(() => Math.max(1, ...(usage.value?.by_day ?? []).map(d => d.credits)))
function share(credits: number) {
  return usage.value?.total ? Math.round((credits / usage.value.total) * 100) : 0
}
</script>

<template>
  <UDashboardPanel id="organization-usage">
    <template #header>
      <UDashboardNavbar title="Organization usage">
        <template #leading>
          <UDashboardSidebarCollapse />
        </template>
        <template #right>
          <UButton
            to="/settings/organization"
            icon="i-lucide-arrow-left"
            color="neutral"
            variant="ghost"
            size="sm"
          >
            Organization
          </UButton>
        </template>
      </UDashboardNavbar>
    </template>

    <template #body>
      <div class="max-w-4xl space-y-6">
        <UAlert
          v-if="!org"
          color="neutral"
          variant="subtle"
          icon="i-lucide-building-2"
          title="No organization selected"
          description="Select an organization in Settings → Organization to see what its credits went on."
        />

        <template v-else>
          <div class="flex flex-wrap items-center justify-between gap-3">
            <div>
              <p class="text-sm text-muted">
                {{ org.name }} · {{ usage?.everyone ? "everyone's spending" : 'your spending in it' }}
              </p>
              <p class="text-2xl font-semibold tabular-nums">
                {{ (usage?.total ?? 0).toLocaleString() }} credits
              </p>
              <p class="text-xs text-muted">
                {{ (usage?.balance ?? org.credits).toLocaleString() }} left
              </p>
            </div>
            <USelect
              v-model="days"
              :items="periods"
              value-key="value"
              class="w-40"
              aria-label="Period"
            />
          </div>

          <USkeleton
            v-if="isLoading"
            class="h-60 rounded-xl"
          />
          <template v-else-if="usage">
            <p
              v-if="!usage.everyone"
              class="text-xs text-muted"
            >
              Only your own: the organization's owner and admins see everyone's.
            </p>

            <!-- By day -->
            <div
              class="rounded-xl border border-default p-4"
              data-testid="usage-by-day"
            >
              <p class="text-sm font-semibold mb-3">
                By day
              </p>
              <p
                v-if="!usage.by_day.length"
                class="text-sm text-muted"
              >
                Nothing spent in this period.
              </p>
              <div
                v-else
                class="flex items-end gap-1 h-28"
              >
                <UTooltip
                  v-for="d in usage.by_day"
                  :key="d.day"
                  :text="`${d.day}: ${d.credits} credits`"
                >
                  <div
                    class="flex-1 min-w-1 rounded-t bg-primary/70"
                    :style="{ height: `${Math.max(4, (d.credits / top) * 100)}%` }"
                  />
                </UTooltip>
              </div>
            </div>

            <div class="grid grid-cols-1 md:grid-cols-2 gap-6">
              <div
                class="rounded-xl border border-default overflow-hidden"
                data-testid="usage-by-person"
              >
                <p class="text-sm font-semibold px-4 py-3 border-b border-default">
                  By person
                </p>
                <div
                  v-for="p in usage.by_person"
                  :key="p.user_id"
                  class="flex items-center gap-3 px-4 py-2.5 border-b border-default last:border-b-0"
                >
                  <div class="flex-1 min-w-0">
                    <p class="text-sm truncate">
                      {{ p.name || p.email || 'A member' }}
                    </p>
                    <p class="text-xs text-muted">
                      {{ p.charges }} charges
                    </p>
                  </div>
                  <span class="text-sm tabular-nums">{{ p.credits.toLocaleString() }}</span>
                  <span class="text-xs text-muted w-10 text-right tabular-nums">{{ share(p.credits) }}%</span>
                </div>
                <p
                  v-if="!usage.by_person.length"
                  class="text-sm text-muted px-4 py-3"
                >
                  Nobody spent anything.
                </p>
              </div>

              <div
                class="rounded-xl border border-default overflow-hidden"
                data-testid="usage-by-agent"
              >
                <p class="text-sm font-semibold px-4 py-3 border-b border-default">
                  By agent
                </p>
                <div
                  v-for="a in usage.by_agent"
                  :key="a.agent_id ?? 'none'"
                  class="flex items-center gap-3 px-4 py-2.5 border-b border-default last:border-b-0"
                >
                  <div class="flex-1 min-w-0">
                    <NuxtLink
                      v-if="a.agent_id && a.name"
                      :to="`/agents/${a.agent_id}`"
                      class="text-sm truncate hover:underline"
                    >
                      {{ a.name }}
                    </NuxtLink>
                    <p
                      v-else
                      class="text-sm truncate text-muted"
                    >
                      {{ a.agent_id ? 'A deleted agent' : 'Evals, optimizations and other charges' }}
                    </p>
                    <p class="text-xs text-muted">
                      {{ a.charges }} charges
                    </p>
                  </div>
                  <span class="text-sm tabular-nums">{{ a.credits.toLocaleString() }}</span>
                  <span class="text-xs text-muted w-10 text-right tabular-nums">{{ share(a.credits) }}%</span>
                </div>
                <p
                  v-if="!usage.by_agent.length"
                  class="text-sm text-muted px-4 py-3"
                >
                  No agent spent anything.
                </p>
              </div>
            </div>
          </template>
        </template>
      </div>
    </template>
  </UDashboardPanel>
</template>
