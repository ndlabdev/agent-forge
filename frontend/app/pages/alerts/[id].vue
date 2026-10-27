<script setup lang="ts">
import type { AlertRuleUpdate, AlertRuleCreate } from '~/types/alert'
import { useAlertIncidentsQuery, useAlertRuleDetailQuery, useAlertSummaryQuery, useDeleteAlertRuleMutation, useSnoozeAlertRuleMutation, useUpdateAlertRuleMutation } from '~/queries/useAlerts'
import { ruleChip, ruleSentence, shortDate } from '~/utils/alerts'

definePageMeta({ middleware: 'auth' })

const route = useRoute()
const id = computed(() => route.params.id as string)
const toast = useToast()
const router = useRouter()

const { data: ruleData, isLoading, isError } = useAlertRuleDetailQuery(id)

const rule = computed(() => ruleData.value?.data ?? null)

const updateRule = useUpdateAlertRuleMutation()
const deleteRule = useDeleteAlertRuleMutation()

const showDelete = ref(false)

// Its incidents, open first; its alerts from before incidents, summed.
const incidentsQ = useAlertIncidentsQuery(() => ({ state: 'all' as const, rule_id: id.value, limit: 10, since_incidents: true }))
const incidents = computed(() => incidentsQ.data.value?.pages.flatMap(p => p.data) ?? [])
const summaryQ = useAlertSummaryQuery()
const before = computed(() => summaryQ.data.value?.data?.before.find(b => b.rule_id === id.value))
const chip = computed(() => rule.value ? ruleChip(rule.value) : null)

const snooze = useSnoozeAlertRuleMutation()
const snoozed = computed(() => !!rule.value?.muted_until && new Date(rule.value.muted_until) > new Date())
async function onSnooze(minutes: number) {
  try {
    await snooze.mutateAsync({ id: id.value, minutes })
    toast.add({ title: minutes ? `Snoozed for ${minutes >= 1440 ? 'a day' : 'an hour'}` : 'Awake again', color: 'success' })
  } catch (err: unknown) {
    toast.add({ title: 'Couldn\'t snooze it', description: getErrorMessage(err, ''), color: 'error' })
  }
}

async function onSubmit(data: AlertRuleCreate | AlertRuleUpdate) {
  try {
    await updateRule.mutateAsync({ id: id.value, data: data as AlertRuleUpdate })
    toast.add({ title: 'Rule saved', color: 'success' })
  } catch (err: unknown) {
    toast.add({ title: 'Couldn\'t save it', description: getErrorMessage(err, ''), color: 'error' })
  }
}

async function onDelete() {
  try {
    await deleteRule.mutateAsync(id.value)
    toast.add({ title: 'Rule deleted', color: 'success' })
    await router.push('/alerts')
  } catch (err: unknown) {
    toast.add({ title: 'Couldn\'t delete it', description: getErrorMessage(err, ''), color: 'error' })
  }
}
</script>

<template>
  <UDashboardPanel id="alert-edit">
    <template #header>
      <UDashboardNavbar>
        <template #leading>
          <UDashboardSidebarCollapse />
        </template>
        <template #title>
          <div class="flex items-center gap-2.5">
            <UButton
              to="/alerts"
              icon="i-lucide-arrow-left"
              color="neutral"
              variant="ghost"
              size="xs"
              aria-label="Back to Alerts"
            />
            <USeparator
              orientation="vertical"
              class="h-4"
            />
            <span class="text-sm font-semibold truncate max-w-48 sm:max-w-none">
              {{ rule ? ruleSentence(rule) : 'Rule' }}
            </span>
          </div>
        </template>
        <template #right>
          <div class="flex items-center gap-2">
            <UButton
              v-if="rule"
              :icon="snoozed ? 'i-lucide-bell' : 'i-lucide-bell-off'"
              color="neutral"
              variant="outline"
              size="sm"
              :loading="snooze.isPending.value"
              :label="snoozed ? 'Wake' : 'Snooze a day'"
              @click="onSnooze(snoozed ? 0 : 1440)"
            />
            <UButton
              icon="i-lucide-trash-2"
              color="error"
              variant="ghost"
              size="sm"
              aria-label="Delete this rule"
              @click="showDelete = true"
            />
          </div>
        </template>
      </UDashboardNavbar>
    </template>

    <template #body>
      <div
        v-if="isLoading"
        class="space-y-4"
      >
        <USkeleton class="h-96 rounded-lg" />
      </div>

      <UEmpty
        v-else-if="isError"
        icon="i-lucide-shield-off"
        title="Rule not found"
        description="This alert rule may have been deleted."
        :actions="[
          { label: 'Back to Alerts', to: '/alerts', icon: 'i-lucide-arrow-left', color: 'neutral' as const, variant: 'outline' as const }
        ]"
      />

      <div
        v-else-if="rule"
        class="primary-aa max-w-6xl space-y-8"
      >
        <p
          v-if="chip"
          class="flex flex-wrap items-center gap-2 text-sm"
        >
          <UBadge
            :color="chip.color"
            variant="outline"
          >
            {{ chip.label }}
          </UBadge>
          <span
            v-if="rule.last_checked_at"
            class="text-toned"
          >checked {{ formatTimeAgo(rule.last_checked_at) }}</span>
        </p>
        <AlertForm
          :initial="rule"
          :loading="updateRule.isPending.value"
          is-edit
          @submit="onSubmit"
        />
        <section
          aria-labelledby="rule-incidents"
          class="space-y-3 max-w-4xl"
        >
          <h2
            id="rule-incidents"
            class="text-lg font-semibold"
          >
            Its incidents
          </h2>
          <p
            v-if="!incidents.length && !incidentsQ.isLoading.value"
            class="text-sm text-toned"
          >
            It hasn't gone off since alerts became incidents.
          </p>
          <ol
            v-else
            class="rounded-xl border border-default divide-y divide-default"
          >
            <AlertIncidentRow
              v-for="inc in incidents"
              :key="inc.id"
              :incident="inc"
            />
          </ol>
          <p
            v-if="before"
            class="text-sm text-toned"
            data-testid="rule-before"
          >
            Before that, it went off {{ formatNumber(before.incidents) }} time{{ before.incidents === 1 ? '' : 's' }},
            {{ shortDate(before.first) }} to {{ shortDate(before.last) }}: {{ formatNumber(before.alerts) }} alert{{ before.alerts === 1 ? '' : 's' }}.
          </p>
        </section>
      </div>

      <!-- Delete confirmation -->
      <CommonConfirmModal
        :open="showDelete"
        title="Delete this rule?"
        description="It goes, with its history."
        confirm-label="Delete"
        confirm-color="error"
        :loading="deleteRule.isPending.value"
        @close="showDelete = false"
        @confirm="onDelete"
      />
    </template>
  </UDashboardPanel>
</template>
