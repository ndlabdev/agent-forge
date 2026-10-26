<script setup lang="ts">
import type { DashboardSummary } from '~/types/dashboard'

/** The period in three figures, each with what it compares to
 * (docs/DASHBOARD_PLAN.md §9, direction A): runs with their trend, failures
 * as a share of finished runs, credits used against what's left. */
const props = defineProps<{
  numbers: DashboardSummary['numbers']
  credits: DashboardSummary['credits']
  space: DashboardSummary['space']
}>()
const period = defineModel<7 | 30>('period', { required: true })

const PERIODS = [{ label: '7 days', value: 7 as const }, { label: '30 days', value: 30 as const }]
const whose = computed(() => props.space.org_id
  ? (props.space.everyone ? `everyone's runs in ${props.space.name}` : `your runs in ${props.space.name}`)
  : 'your runs of your own agents')

const failedShare = computed(() => {
  const n = props.numbers
  return n.succeeded + n.failed ? Math.round(100 * n.failed / (n.succeeded + n.failed)) : 0
})
// Against the period before: "+12 vs the 7 days before", or "none the 7 days before".
function versus(now: number, before: number) {
  const span = `the ${period.value} days before`
  if (!before) return now ? `0 in ${span}` : ''
  const d = now - before
  return d === 0 ? `same as ${span}` : `${d > 0 ? '+' : '−'}${formatNumber(Math.abs(d))} vs ${span}`
}
const runsVs = computed(() => versus(props.numbers.runs, props.numbers.previous.runs))
const failedVs = computed(() => versus(props.numbers.failed, props.numbers.previous.failed))
// Fewer failures is the good direction.
const failedTone = computed(() => {
  const d = props.numbers.failed - props.numbers.previous.failed
  return !props.numbers.previous.failed || d === 0 ? 'text-toned' : d > 0 ? 'text-error' : 'text-success'
})
const creditsVs = computed(() => versus(props.credits.used, props.credits.previous_used))
// What's left of a month's credits (more than a month's: full).
const leftShare = computed(() => props.credits.monthly
  ? Math.min(100, Math.round(100 * props.credits.balance / props.credits.monthly))
  : null)
const tierName = computed(() => props.credits.tier[0]!.toUpperCase() + props.credits.tier.slice(1))
</script>

<template>
  <section
    class="rounded-xl border border-default bg-default"
    aria-labelledby="dash-kpi-title"
    data-testid="dashboard-numbers"
  >
    <div class="flex flex-wrap items-center justify-between gap-2 px-4 sm:px-5 py-3 border-b border-default">
      <h2
        id="dash-kpi-title"
        class="text-sm font-semibold"
      >
        Last {{ period }} days <span class="font-normal text-toned">· {{ whose }}</span>
      </h2>
      <div
        role="group"
        aria-label="Period"
        class="flex items-center gap-0.5 rounded-lg bg-elevated p-0.5"
      >
        <UButton
          v-for="opt in PERIODS"
          :key="opt.value"
          size="xs"
          color="neutral"
          :label="opt.label"
          :variant="period === opt.value ? 'solid' : 'ghost'"
          :aria-pressed="period === opt.value"
          @click="period = opt.value"
        />
      </div>
    </div>

    <div class="grid grid-cols-2 sm:grid-cols-3">
      <div class="col-span-2 sm:col-span-1 px-4 sm:px-5 py-4 flex items-end justify-between gap-3 min-w-0">
        <div class="min-w-0">
          <p class="text-xs text-toned">
            Runs
          </p>
          <p
            class="text-3xl font-bold tabular-nums leading-tight"
            data-testid="kpi-runs"
          >
            {{ formatNumber(numbers.runs) }}
          </p>
          <p class="text-xs font-medium text-success">
            {{ formatNumber(numbers.succeeded) }} succeeded
          </p>
          <p
            v-if="runsVs"
            class="text-xs text-toned"
          >
            {{ runsVs }}
          </p>
        </div>
        <RunMiniBars :daily="numbers.daily" />
      </div>

      <div class="px-4 sm:px-5 py-4 min-w-0 border-t sm:border-t-0 sm:border-l border-default">
        <p class="text-xs text-toned">
          Failed
        </p>
        <p
          class="text-3xl font-bold tabular-nums leading-tight"
          :class="numbers.failed ? 'text-error' : ''"
        >
          {{ formatNumber(numbers.failed) }}
        </p>
        <div
          class="mt-1.5 h-1.5 rounded-full bg-elevated"
          role="img"
          :aria-label="numbers.success_rate === null ? 'No finished runs' : `${failedShare}% of finished runs failed`"
        >
          <div
            class="h-1.5 rounded-full bg-error"
            :style="{ width: `${failedShare}%` }"
          />
        </div>
        <p class="mt-1 text-xs text-toned">
          <template v-if="numbers.success_rate === null">
            None finished yet
          </template>
          <template v-else>
            {{ failedShare }}% of finished runs<template v-if="numbers.failed">
              ·
              <NuxtLink
                to="/runs?status=error"
                class="underline underline-offset-2"
              >see them</NuxtLink>
            </template>
          </template>
        </p>
        <p
          v-if="failedVs"
          class="text-xs"
          :class="failedTone"
        >
          {{ failedVs }}
        </p>
      </div>

      <div class="px-4 sm:px-5 py-4 min-w-0 border-t border-l sm:border-t-0 border-default">
        <p class="text-xs text-toned">
          Credits used{{ credits.used_by === 'you' ? ' by you' : '' }}
        </p>
        <p class="text-3xl font-bold tabular-nums leading-tight">
          {{ formatNumber(credits.used) }}
        </p>
        <div
          v-if="leftShare !== null"
          class="mt-1.5 h-1.5 rounded-full bg-elevated"
          role="img"
          :aria-label="`${credits.balance.toLocaleString()} credits left; ${credits.monthly.toLocaleString()} a month`"
        >
          <div
            class="h-1.5 rounded-full bg-primary"
            :style="{ width: `${leftShare}%` }"
          />
        </div>
        <p class="mt-1 text-xs text-toned">
          {{ credits.balance.toLocaleString() }} left<template v-if="credits.monthly">
            of {{ credits.monthly.toLocaleString() }} a month on {{ tierName }}
          </template><template v-if="credits.can_top_up">
            ·
            <NuxtLink
              to="/settings/billing"
              class="underline underline-offset-2"
            >Add credits</NuxtLink>
          </template>
        </p>
        <p
          v-if="creditsVs"
          class="text-xs text-toned"
        >
          {{ creditsVs }}
        </p>
      </div>
    </div>
  </section>
</template>
