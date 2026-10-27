<script setup lang="ts">
import type { AlertIncidentOut, AlertRuleOut } from '~/types/alert'
import { useAgentAnalyticsQuery } from '~/queries/useAnalytics'
import { useMuteAlertIncidentMutation, useSnoozeAlertRuleMutation } from '~/queries/useAlerts'
import { failedRunsLink, openSince, reasonLabel, ruleSentence, shortDate, shortWhen, tellingText } from '~/utils/alerts'
import { getErrorMessage } from '~/utils/error'

/** An open incident (docs/ALERTS_PLAN.md, direction A): what is wrong and
 * since when, why, its failures a day over the last 30, the way to its failed
 * runs, and a snooze. */
const props = defineProps<{ incident: AlertIncidentOut, rule?: AlertRuleOut }>()

const toast = useToast()
const inc = computed(() => props.incident)
const ctx = computed(() => inc.value.context)
const failures = computed(() => ['consecutive_failures', 'error_rate'].includes(inc.value.metric))

// Its agent's failed runs a day (the same numbers as its Monitoring tab).
const agentId = computed(() => inc.value.agent_id ?? '')
const analytics = useAgentAnalyticsQuery(agentId, 30, () => !!inc.value.agent_id && failures.value)
const days = computed(() => failures.value && inc.value.agent_id ? (analytics.data.value?.data?.daily ?? []) : [])
const most = computed(() => Math.max(1, ...days.value.map(d => d.failed)))
const daysLabel = computed(() => {
  const busiest = days.value.reduce((a, d) => (d.failed > a.failed ? d : a), { date: '', failed: 0 } as { date: string, failed: number })
  const total = days.value.reduce((n, d) => n + d.failed, 0)
  return total ? `${total} failed runs in 30 days; most on ${busiest.date ? shortDate(busiest.date) : '—'} (${busiest.failed})` : 'No failed runs in 30 days'
})

const reasons = computed(() => ctx.value.reasons ?? [])
const otherReasons = computed(() => reasons.value.slice(1).map(r => `${reasonLabel(r.code).toLowerCase()} (${r.count})`).join(', '))

const snooze = useSnoozeAlertRuleMutation()
const mute = useMuteAlertIncidentMutation()
async function act(what: 'hour' | 'day' | 'end' | 'unmute') {
  try {
    if (what === 'end' || what === 'unmute') await mute.mutateAsync({ id: inc.value.id, muted: what === 'end' })
    else await snooze.mutateAsync({ id: inc.value.rule_id, minutes: what === 'hour' ? 60 : 1440 })
    toast.add({
      title: { hour: 'Snoozed for an hour', day: 'Snoozed for a day', end: 'No more reminders of it', unmute: 'Reminders back on' }[what],
      description: what === 'end' ? 'You\'ll still hear when it\'s over.' : undefined,
      color: 'success'
    })
  } catch (err: unknown) {
    toast.add({ title: 'Couldn\'t snooze it', description: getErrorMessage(err, ''), color: 'error' })
  }
}
const snoozeItems = computed(() => [[
  { label: 'For an hour', icon: 'i-lucide-clock', onSelect: () => act('hour') },
  { label: 'For a day', icon: 'i-lucide-calendar', onSelect: () => act('day') },
  inc.value.muted
    ? { label: 'Remind me again', icon: 'i-lucide-bell', onSelect: () => act('unmute') }
    : { label: 'Until it ends', icon: 'i-lucide-bell-off', onSelect: () => act('end') }
]])
</script>

<template>
  <article
    class="rounded-2xl border border-error/30 bg-error/5 p-5 space-y-4"
    data-testid="alert-incident"
  >
    <div class="flex flex-wrap justify-between gap-3">
      <div class="min-w-0 space-y-1">
        <p class="text-xs font-semibold uppercase tracking-wide text-error">
          {{ openSince(inc) }}
        </p>
        <h3 class="text-lg font-semibold leading-snug">
          {{ inc.headline }}
        </h3>
        <p
          v-if="ctx.last_run_at || ctx.schedules_on"
          class="text-sm text-toned"
        >
          <template v-if="ctx.recent_failures?.length">
            Last failed {{ shortWhen(ctx.recent_failures[0]!.at) }}.
          </template>
          <template v-if="ctx.schedules_on">
            {{ ctx.schedules_on }} schedule{{ ctx.schedules_on === 1 ? ' is' : 's are' }} still on.
          </template>
        </p>
      </div>
      <div class="flex flex-wrap gap-2 items-start">
        <UButton
          v-if="failures"
          :to="failedRunsLink(inc.agent_id)"
          icon="i-lucide-list-x"
          size="sm"
          label="See failed runs"
          class="primary-aa"
        />
        <UButton
          v-if="inc.agent_id"
          :to="`/agents/${inc.agent_id}`"
          size="sm"
          color="neutral"
          variant="outline"
          label="Open agent"
        />
        <UDropdownMenu :items="snoozeItems">
          <UButton
            size="sm"
            color="neutral"
            variant="outline"
            :icon="inc.muted ? 'i-lucide-bell-off' : undefined"
            :label="inc.muted ? 'Reminders off' : 'Snooze'"
            trailing-icon="i-lucide-chevron-down"
            :loading="snooze.isPending.value || mute.isPending.value"
          />
        </UDropdownMenu>
      </div>
    </div>

    <div
      v-if="reasons.length || days.length"
      class="grid gap-5 md:grid-cols-2"
    >
      <div
        v-if="reasons.length"
        class="space-y-1"
      >
        <p class="text-sm font-semibold text-toned">
          Why
        </p>
        <p>
          <b>{{ reasonLabel(reasons[0]!.code) }}</b>: {{ formatNumber(reasons[0]!.count) }} of {{ formatNumber(ctx.failed ?? 0) }} failures in the last 30 days.
          <template v-if="otherReasons">
            The rest: {{ otherReasons }}.
          </template>
        </p>
      </div>
      <div
        v-if="days.length"
        class="space-y-1"
      >
        <p class="text-sm font-semibold text-toned">
          Failed runs a day, last 30 days
        </p>
        <div
          role="img"
          :aria-label="daysLabel"
          class="flex items-end gap-0.5 h-16 border-b border-default"
        >
          <div
            v-for="d in days"
            :key="d.date"
            class="flex-1 rounded-t-sm bg-error"
            :style="{ height: `${Math.round(d.failed * 100 / most)}%` }"
          />
        </div>
        <div class="flex justify-between text-xs text-toned">
          <span>{{ shortDate(days[0]!.date) }}</span>
          <span>{{ shortDate(days[days.length - 1]!.date) }}</span>
        </div>
      </div>
    </div>

    <p class="text-sm text-toned border-t border-error/20 pt-3">
      From the rule "{{ rule ? ruleSentence(rule) : inc.rule_name }}".
      <template v-if="inc.last_notified_at">
        Last told you {{ shortWhen(inc.last_notified_at) }}.
      </template>
      <template v-else>
        Not told yet: the rule is snoozed.
      </template>
      <template v-if="rule">
        {{ tellingText(rule) }}
      </template>
      <template v-if="inc.muted">
        Reminders of this one are off.
      </template>
    </p>
  </article>
</template>
