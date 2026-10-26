<script setup lang="ts">
import type { DashboardSummary } from '~/types/dashboard'

/** How the period went in the selected space: runs counted as the Runs page
 * counts them, failures as a share of finished runs, credits by the ledger. */
const props = defineProps<{
  numbers: DashboardSummary['numbers']
  credits: DashboardSummary['credits']
  space: DashboardSummary['space']
}>()
const period = defineModel<7 | 30>('period', { required: true })

const PERIODS = [{ label: '7 days', value: 7 as const }, { label: '30 days', value: 30 as const }]
const failedShare = computed(() => {
  const n = props.numbers
  return n.succeeded + n.failed ? Math.round(100 * n.failed / (n.succeeded + n.failed)) : 0
})
const whose = computed(() => props.space.org_id
  ? (props.space.everyone ? `Everyone's runs in ${props.space.name}` : `Your runs in ${props.space.name}`)
  : 'Your runs of your own agents')
</script>

<template>
  <section
    class="space-y-3"
    aria-labelledby="dash-numbers-title"
    data-testid="dashboard-numbers"
  >
    <div class="flex flex-wrap items-center justify-between gap-2">
      <div>
        <h2
          id="dash-numbers-title"
          class="text-sm font-semibold"
        >
          Last {{ period }} days
        </h2>
        <p class="text-xs text-toned">
          {{ whose }} ·
          <NuxtLink
            to="/runs"
            class="underline underline-offset-2"
          >all runs</NuxtLink>
        </p>
      </div>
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

    <div class="grid grid-cols-2 sm:grid-cols-3 gap-3">
      <div class="rounded-xl border border-default p-3">
        <p class="text-xs text-toned">
          Runs
        </p>
        <p class="text-xl font-semibold tabular-nums">
          {{ formatNumber(numbers.runs) }}
        </p>
        <p class="text-xs text-toned">
          {{ formatNumber(numbers.succeeded) }} succeeded
        </p>
      </div>
      <div class="rounded-xl border border-default p-3">
        <p class="text-xs text-toned">
          Failed
        </p>
        <p
          class="text-xl font-semibold tabular-nums"
          :class="numbers.failed ? 'text-error' : ''"
        >
          {{ formatNumber(numbers.failed) }}
        </p>
        <p class="text-xs text-toned">
          {{ numbers.success_rate === null ? 'None finished yet' : `${failedShare}% of finished runs` }}
        </p>
      </div>
      <div class="col-span-2 sm:col-span-1 rounded-xl border border-default p-3">
        <p class="text-xs text-toned">
          Credits used{{ credits.used_by === 'you' ? ' by you' : '' }}
        </p>
        <p class="text-xl font-semibold tabular-nums">
          {{ formatNumber(credits.used) }}
        </p>
        <p class="text-xs text-toned">
          {{ formatNumber(credits.balance) }} left<template v-if="credits.monthly">
            · {{ credits.monthly.toLocaleString() }} a month on {{ credits.tier[0]!.toUpperCase() + credits.tier.slice(1) }}
          </template>
          <template v-if="credits.can_top_up">
            ·
            <NuxtLink
              to="/settings/billing"
              class="underline underline-offset-2"
            >Add credits</NuxtLink>
          </template>
        </p>
      </div>
    </div>

    <div
      v-if="numbers.runs"
      class="rounded-xl border border-default p-4"
    >
      <h3 class="text-xs font-medium text-toned mb-2">
        Runs per day
      </h3>
      <RunOutcomeChart
        :daily="numbers.daily"
        :height="180"
      />
    </div>
  </section>
</template>
