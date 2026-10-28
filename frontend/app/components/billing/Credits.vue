<script setup lang="ts">
import type { BillingSummary } from '~/types/billing'
import { billingDay, lastsFor } from '~/utils/billing'

/** The account: how many credits, how fast they go, how long they last, when
 * more come (docs/BILLING_PLAN.md, direction A). */
const props = defineProps<{ summary: BillingSummary }>()
defineEmits<{ buy: [], how: [] }>()

const s = computed(() => props.summary.spending)
const lasts = computed(() => lastsFor(s.value.lasts_days))
const low = computed(() => props.summary.low_credit_threshold != null && props.summary.balance <= props.summary.low_credit_threshold)
const next = computed(() => {
  const p = props.summary.plan
  if (p.next_credits_at && p.monthly_credits) return `${p.monthly_credits.toLocaleString()} on ${billingDay(p.next_credits_at)}`
  if (p.source === 'stripe' && (p.status === 'past_due' || p.status === 'unpaid')) return 'Once a payment goes through'
  return 'None planned'
})
</script>

<template>
  <section
    aria-labelledby="credits-title"
    class="rounded-xl border bg-default p-5 sm:p-6 flex flex-wrap gap-x-10 gap-y-5 items-center"
    :class="low ? 'border-warning/60' : 'border-default'"
    data-testid="billing-credits"
  >
    <div class="flex-[1_1_16rem] min-w-0 space-y-1">
      <h3
        id="credits-title"
        class="text-xs font-semibold uppercase tracking-wide text-toned"
      >
        Credits
      </h3>
      <p class="text-4xl font-bold tabular-nums text-highlighted">
        {{ summary.balance.toLocaleString() }}
      </p>
      <p class="text-sm text-toned">
        <template v-if="lasts">
          About {{ s.per_day }} a day over the last 30 days, so they last <b class="text-highlighted font-semibold">{{ lasts }}</b>.
        </template>
        <template v-else>
          Nothing spent in the last 30 days.
        </template>
      </p>
      <p
        v-if="low"
        class="text-sm font-medium text-highlighted"
      >
        Below your alert ({{ summary.low_credit_threshold }}): add some before runs stop.
      </p>
    </div>
    <dl class="flex-[1_1_17rem] min-w-0 grid grid-cols-[max-content_1fr] gap-x-6 gap-y-1.5 text-sm [&>dt]:whitespace-nowrap">
      <dt class="text-toned">
        Spent, last 7 days
      </dt>
      <dd class="text-right tabular-nums font-semibold">
        {{ s.last_7_days.toLocaleString() }}
      </dd>
      <dt class="text-toned">
        Spent, last 30 days
      </dt>
      <dd class="text-right tabular-nums font-semibold">
        {{ s.last_30_days.toLocaleString() }}
      </dd>
      <dt class="text-toned">
        Next credits
      </dt>
      <dd class="text-right font-semibold">
        {{ next }}
      </dd>
      <template v-if="summary.space === 'personal'">
        <dt class="text-toned">
          You're told below
        </dt>
        <dd class="text-right">
          <NuxtLink
            to="/settings/usage-alerts"
            class="underline underline-offset-2"
          >{{ summary.low_credit_threshold != null ? `${summary.low_credit_threshold} credits` : 'Off' }}</NuxtLink>
        </dd>
      </template>
    </dl>
    <div class="flex flex-col gap-2 shrink-0">
      <UButton
        v-if="summary.can_manage && summary.payments_enabled"
        icon="i-lucide-plus"
        label="Buy credits"
        data-testid="billing-buy"
        @click="$emit('buy')"
      />
      <UButton
        variant="link"
        color="neutral"
        size="sm"
        label="How credits work"
        class="justify-center"
        @click="$emit('how')"
      />
    </div>
  </section>
</template>
