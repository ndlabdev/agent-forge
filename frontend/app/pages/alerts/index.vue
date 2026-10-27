<script setup lang="ts">
import type { AlertRuleOut } from '~/types/alert'
import {
  useAlertIncidentsQuery, useAlertRulesQuery, useAlertSummaryQuery, useDeleteAlertRuleMutation, useUpdateAlertRuleMutation
} from '~/queries/useAlerts'
import { useUserQuery } from '~/queries/useUser'
import { ruleSentence, shortDate } from '~/utils/alerts'
import { getErrorMessage } from '~/utils/error'

definePageMeta({ middleware: 'auth' })

// docs/ALERTS_PLAN.md, direction A: what needs attention now (open incidents,
// why, since when), your rules as sentences with where each stands, the busy
// agents no rule names, the history as incidents — and, in your own space,
// your credits. All of it in the space selected in the app.
const toast = useToast()
const route = useRoute()
const { data: me } = useUserQuery()
const personal = computed(() => !me.value?.data?.active_org_id)

const summaryQ = useAlertSummaryQuery()
const summary = computed(() => summaryQ.data.value?.data)
const tierBlocked = computed(() => summary.value?.tier === 'free')
const ready = computed(() => !!summary.value && !tierBlocked.value)

const rulesQ = useAlertRulesQuery(ready)
const rules = computed(() => rulesQ.data.value?.data ?? [])
const ruleById = computed(() => new Map(rules.value.map(r => [r.id, r])))
const lastChecked = computed(() => rules.value.map(r => r.last_checked_at).filter(Boolean).sort().at(-1))

const openQ = useAlertIncidentsQuery({ state: 'open', limit: 20 }, ready)
const open = computed(() => openQ.data.value?.pages.flatMap(p => p.data) ?? [])
// Since incidents began; the alerts sent before are summed per rule (summary.before).
const endedQ = useAlertIncidentsQuery({ state: 'ended', limit: 20, since_incidents: true }, ready)
const ended = computed(() => endedQ.data.value?.pages.flatMap(p => p.data) ?? [])
const endedTotal = computed(() => endedQ.data.value?.pages[0]?.meta.total ?? 0)

// From an alert's email: that incident, at the top.
const focus = computed(() => typeof route.query.incident === 'string' ? route.query.incident : undefined)
const openSorted = computed(() => [...open.value].sort((a, b) => Number(b.id === focus.value) - Number(a.id === focus.value)))

const toggleRule = useUpdateAlertRuleMutation()
const deleteRule = useDeleteAlertRuleMutation()
const deleteTarget = ref<AlertRuleOut | null>(null)

async function onToggle(rule: AlertRuleOut) {
  try {
    await toggleRule.mutateAsync({ id: rule.id, data: { is_active: !rule.is_active } })
    toast.add({ title: rule.is_active ? 'Rule off' : 'Rule on', description: rule.is_active ? 'Its open alerts ended without a word.' : undefined, color: 'success' })
  } catch (err: unknown) {
    toast.add({ title: 'Couldn\'t change it', description: getErrorMessage(err, ''), color: 'error' })
  }
}

async function onDelete() {
  if (!deleteTarget.value) return
  try {
    await deleteRule.mutateAsync(deleteTarget.value.id)
    toast.add({ title: 'Rule deleted', color: 'success' })
  } catch (err: unknown) {
    toast.add({ title: 'Couldn\'t delete it', description: getErrorMessage(err, ''), color: 'error' })
  } finally {
    deleteTarget.value = null
  }
}

function timeAgo(iso?: string | null) {
  // Mid-sentence: "checked just now", not "checked Just now".
  const text = iso ? formatTimeAgo(iso) : ''
  return text.charAt(0).toLowerCase() + text.slice(1)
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
          <div class="flex items-center gap-2">
            <UButton
              v-if="personal"
              to="#credits"
              icon="i-lucide-coins"
              color="neutral"
              variant="outline"
              size="sm"
              label="Credit alerts"
              class="hidden sm:inline-flex"
            />
            <UButton
              v-if="!tierBlocked"
              to="/alerts/new"
              icon="i-lucide-plus"
              size="sm"
              label="New rule"
              class="primary-aa"
            />
          </div>
        </template>
      </UDashboardNavbar>
    </template>

    <template #body>
      <div class="primary-aa w-full max-w-5xl space-y-9">
        <USkeleton
          v-if="summaryQ.isLoading.value"
          class="h-40 rounded-2xl"
        />

        <UEmpty
          v-else-if="tierBlocked"
          icon="i-lucide-lock"
          title="Alerts on your agents come with Pro and Business"
          description="Hear when an agent keeps failing, slows down, spends too much or stops running."
          :actions="[{ label: 'See plans', to: '/settings/billing' }]"
        />

        <template v-else-if="summary">
          <!-- 1. What needs attention now -->
          <section
            aria-labelledby="alerts-now"
            class="space-y-3"
          >
            <div class="flex flex-wrap items-baseline gap-x-3 gap-y-1">
              <h2
                id="alerts-now"
                class="text-xl font-semibold"
              >
                Needs attention
              </h2>
              <span class="text-sm text-toned">
                {{ open.length ? `${open.length} open` : 'nothing open' }}<template v-if="lastChecked"> · checked {{ timeAgo(lastChecked) }}</template>
              </span>
            </div>
            <USkeleton
              v-if="openQ.isLoading.value"
              class="h-44 rounded-2xl"
            />
            <div
              v-else-if="!open.length"
              class="rounded-2xl border border-default px-5 py-4 flex items-center gap-3"
            >
              <UIcon
                name="i-lucide-circle-check"
                class="size-5 text-success shrink-0"
              />
              <p>
                {{ summary.rules_on ? 'All quiet: none of your rules holds right now.' : 'No rule is on, so nothing is being watched.' }}
                <span class="text-toned">Rules are checked every 2 minutes.</span>
              </p>
            </div>
            <div
              v-else
              class="space-y-3"
            >
              <AlertIncidentCard
                v-for="inc in openSorted"
                :key="inc.id"
                :incident="inc"
                :rule="ruleById.get(inc.rule_id)"
              />
            </div>
          </section>

          <!-- 2. Rules, as sentences -->
          <section
            aria-labelledby="alerts-rules"
            class="space-y-3"
          >
            <div class="flex flex-wrap items-baseline gap-x-3 gap-y-1">
              <h2
                id="alerts-rules"
                class="text-xl font-semibold"
              >
                Rules
              </h2>
              <span
                v-if="summary.rules"
                class="text-sm text-toned"
              >{{ summary.rules }} · {{ summary.rules_on }} on</span>
            </div>
            <USkeleton
              v-if="rulesQ.isLoading.value"
              class="h-32 rounded-xl"
            />
            <UEmpty
              v-else-if="!rules.length"
              icon="i-lucide-bell-plus"
              title="No rules in this space yet"
              description="Say when you want to hear about your agents: failures in a row, too many failed runs, slow runs, credits spent, or an agent that stops running."
              :actions="[{ label: 'New rule', to: '/alerts/new', icon: 'i-lucide-plus' }]"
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
            <div
              v-if="summary.unwatched.length"
              class="rounded-xl border border-dashed border-default px-4 py-3 space-y-2"
              data-testid="alerts-unwatched"
            >
              <p class="text-sm">
                <b>Busy agents no rule of yours names</b> — add one:
              </p>
              <div class="flex flex-wrap gap-2">
                <UButton
                  v-for="u in summary.unwatched"
                  :key="u.agent_id"
                  :to="`/alerts/new?agent=${u.agent_id}`"
                  icon="i-lucide-plus"
                  color="neutral"
                  variant="outline"
                  size="sm"
                  :label="`${u.agent_name} · ${formatNumber(u.runs)} runs in 30 days${u.failed ? `, ${u.failed} failed` : ''}`"
                />
              </div>
            </div>
          </section>

          <!-- 3. History, as incidents -->
          <section
            aria-labelledby="alerts-history"
            class="space-y-3"
          >
            <div class="flex flex-wrap items-baseline gap-x-3 gap-y-1">
              <h2
                id="alerts-history"
                class="text-xl font-semibold"
              >
                History
              </h2>
              <span class="text-sm text-toned">{{ endedTotal ? `${endedTotal} ended, newest first` : 'nothing has ended since alerts became incidents' }}</span>
            </div>
            <ol
              v-if="ended.length"
              class="rounded-xl border border-default divide-y divide-default"
            >
              <AlertIncidentRow
                v-for="inc in ended"
                :key="inc.id"
                :incident="inc"
              />
            </ol>
            <div
              v-if="summary.before.length"
              class="rounded-xl border border-default px-4 py-3 space-y-1.5"
              data-testid="alerts-before"
            >
              <p class="text-sm text-toned">
                Before alerts became incidents, each rule's alerts, put together:
              </p>
              <ul class="text-sm space-y-1">
                <li
                  v-for="b in summary.before"
                  :key="b.rule_id"
                >
                  <b class="font-semibold">{{ b.rule_name }}</b>
                  <span class="text-toned"> — went off {{ formatNumber(b.incidents) }} time{{ b.incidents === 1 ? '' : 's' }}, {{ shortDate(b.first) }} to {{ shortDate(b.last) }}; {{ formatNumber(b.alerts) }} alert{{ b.alerts === 1 ? '' : 's' }}</span>
                </li>
              </ul>
            </div>
            <UButton
              v-if="endedQ.hasNextPage.value"
              color="neutral"
              variant="outline"
              size="sm"
              :loading="endedQ.isFetchingNextPage.value"
              label="Show more"
              @click="endedQ.fetchNextPage()"
            />
          </section>

          <!-- 4. Your credits (your own space) -->
          <section
            v-if="personal"
            id="credits"
            aria-labelledby="alerts-credits"
            class="space-y-3 scroll-mt-4"
          >
            <h2
              id="alerts-credits"
              class="text-xl font-semibold"
            >
              Credits
            </h2>
            <AlertCreditAlerts />
          </section>
        </template>
      </div>

      <CommonConfirmModal
        :open="!!deleteTarget"
        title="Delete this rule?"
        :description="deleteTarget ? `“${ruleSentence(deleteTarget)}” goes, with its history.` : ''"
        confirm-label="Delete"
        confirm-color="error"
        :loading="deleteRule.isPending.value"
        @close="deleteTarget = null"
        @confirm="onDelete"
      />
    </template>
  </UDashboardPanel>
</template>
