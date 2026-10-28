<script setup lang="ts">
import type { BillingSummary, PortalFlow } from '~/types/billing'
import { PLANS } from '~/utils/plans'
import { billingDay, planState } from '~/utils/billing'

/** The plan in one card: what it is, where it comes from, when it renews or
 * ends, and what you can do about it (docs/BILLING_PLAN.md S3, E5, E10). */
const props = defineProps<{ summary: BillingSummary, busy?: PortalFlow | 'portal' | null }>()
defineEmits<{ choose: [], portal: [flow?: PortalFlow] }>()

const plan = computed(() => props.summary.plan)
const info = computed(() => PLANS.find(p => p.key === plan.value.tier) ?? PLANS[0]!)
const state = computed(() => planState(plan.value))
const paying = computed(() => plan.value.source === 'stripe')
const failed = computed(() => paying.value && (plan.value.status === 'past_due' || plan.value.status === 'unpaid'))
const line = computed(() => {
  const p = plan.value
  if (p.source === 'granted') return `${info.value.desc}. Not paid through Stripe, so it adds no monthly credits.`
  if (p.source === 'free') return `${info.value.desc}. A paid plan adds every model and credits each month.`
  if (p.ends_at) return `Cancelled: it stays until ${billingDay(p.ends_at)}, then ${props.summary.space === 'org' ? 'the organization goes' : 'you go'} back to Free. Your credits stay.`
  if (failed.value) return 'The last payment failed. Stripe tries the card again; update it before it gives up, or the plan ends.'
  const renews = p.renews_at ? ` Renews ${billingDay(p.renews_at)}` : ''
  return `${info.value.price}${info.value.period} · ${p.monthly_credits?.toLocaleString() ?? info.value.credits} credits each month.${renews ? `${renews}.` : ''}`
})
</script>

<template>
  <section
    aria-labelledby="plan-title"
    class="rounded-xl border bg-default p-5 sm:p-6 flex flex-wrap gap-4 items-center"
    :class="failed ? 'border-warning/60' : 'border-default'"
    data-testid="billing-plan"
  >
    <div class="flex-[1_1_22rem] min-w-0 space-y-1">
      <h3
        id="plan-title"
        class="flex flex-wrap items-center gap-2 text-lg font-semibold text-highlighted"
      >
        {{ info.name }}
        <SettingsPill
          v-if="state"
          :tone="state.tone"
        >
          {{ state.label }}
        </SettingsPill>
      </h3>
      <p class="text-sm text-toned">
        {{ line }}
      </p>
    </div>
    <div
      v-if="summary.can_manage"
      class="flex flex-wrap gap-2"
    >
      <UButton
        v-if="failed"
        icon="i-lucide-credit-card"
        label="Update the card"
        :loading="busy === 'payment_method'"
        @click="$emit('portal', 'payment_method')"
      />
      <UButton
        v-else-if="plan.ends_at"
        icon="i-lucide-rotate-ccw"
        label="Keep the plan"
        :loading="busy === 'portal'"
        @click="$emit('portal')"
      />
      <UButton
        color="neutral"
        variant="outline"
        :label="paying ? 'Change plan' : plan.source === 'free' ? 'Choose a plan' : 'See plans'"
        @click="$emit('choose')"
      />
      <UButton
        v-if="summary.has_billing_account && summary.payments_enabled && !plan.ends_at"
        color="neutral"
        variant="ghost"
        icon="i-lucide-external-link"
        label="Manage billing"
        :loading="busy === 'portal'"
        @click="$emit('portal')"
      />
    </div>
    <p
      v-else
      class="text-sm text-toned"
    >
      {{ summary.org?.name }}'s owner manages its plan.
    </p>
  </section>
</template>
