<script setup lang="ts">
import type { BillingSummary, PortalFlow } from '~/types/billing'
import { PLANS, type PlanKey } from '~/utils/plans'
import { billingDay } from '~/utils/billing'

/** Choosing a plan (docs/BILLING_PLAN.md S3, Q3). A paying space changes or
 * cancels in Stripe's portal, at that step; anyone else starts one through
 * Stripe's checkout. The card and the charge are always Stripe's. */
const props = defineProps<{ summary: BillingSummary, busy?: string | null }>()
const open = defineModel<boolean>('open', { default: false })
const emit = defineEmits<{ subscribe: [plan: 'pro' | 'business'], portal: [flow: PortalFlow] }>()

const paying = computed(() => props.summary.plan.source === 'stripe')
const current = computed(() => props.summary.plan.tier)
const who = computed(() => props.summary.space === 'org' ? props.summary.org?.name ?? 'The organization' : 'You')

function action(key: PlanKey): { label: string, onClick?: () => void, disabled?: boolean, primary?: boolean, note?: string } | null {
  if (key === current.value) return { label: 'Current plan', disabled: true }
  if (paying.value) {
    if (key === 'free' && props.summary.plan.ends_at) {
      return { label: `Free from ${billingDay(props.summary.plan.ends_at)}`, disabled: true,
        note: 'Already cancelled. To keep the plan, close this and choose Keep the plan.' }
    }
    if (key === 'free') {
      const until = props.summary.plan.renews_at ?? props.summary.plan.ends_at
      return { label: 'Cancel plan…', onClick: () => emit('portal', 'cancel'),
        note: until ? `It stays until ${billingDay(until)}, then Free.` : 'It stays until the period ends, then Free.' }
    }
    return { label: `Switch to ${key === 'pro' ? 'Pro' : 'Business'}`, primary: true, onClick: () => emit('portal', 'change_plan'),
      note: 'Stripe works out the difference for the rest of the period; the new plan\'s monthly credits come with each renewal.' }
  }
  if (key === 'free') return null
  if (!props.summary.plans_enabled) return { label: 'Not available here', disabled: true, note: 'Plans aren\'t set up on this server.' }
  return { label: `Start ${key === 'pro' ? 'Pro' : 'Business'}`, primary: key === 'pro' || current.value === 'pro',
    onClick: () => emit('subscribe', key as 'pro' | 'business'),
    note: 'The first month\'s credits come once Stripe confirms the payment.' }
}
</script>

<template>
  <UModal
    v-model:open="open"
    :title="paying ? 'Change plan' : 'Choose a plan'"
    :description="paying
      ? `${who} ${who === 'You' ? 'are' : 'is'} on ${PLANS.find(p => p.key === current)?.name}. Credits stay whatever you choose.`
      : `Plans are monthly, through Stripe. Credits ${who === 'You' ? 'you have' : 'it has'} stay.`"
    :ui="{ content: 'sm:max-w-4xl' }"
  >
    <template #body>
      <div
        class="primary-aa grid gap-4 md:grid-cols-3"
        data-testid="billing-plans"
      >
        <div
          v-for="p in PLANS"
          :key="p.key"
          class="rounded-xl border p-4 flex flex-col gap-3"
          :class="p.key === current ? 'border-primary border-2' : 'border-default'"
        >
          <div>
            <p class="flex items-center gap-2 font-semibold text-highlighted">
              {{ p.name }}
              <SettingsPill
                v-if="p.key === current"
                tone="success"
              >
                {{ summary.plan.source === 'granted' ? 'Yours, given' : 'Yours' }}
              </SettingsPill>
            </p>
            <p class="text-2xl font-bold text-highlighted">
              {{ p.price }}<span class="text-sm font-normal text-toned">{{ p.period === 'forever' ? '' : p.period }}</span>
            </p>
            <p class="text-sm text-toned">
              {{ p.credits }} credits {{ p.creditsNote }}
            </p>
          </div>
          <ul class="space-y-1.5 text-sm">
            <li
              v-for="h in p.highlights"
              :key="h"
              class="flex gap-2"
            >
              <UIcon
                name="i-lucide-check"
                class="size-4 shrink-0 mt-0.5 text-toned"
              />
              <span>{{ h }}</span>
            </li>
          </ul>
          <div
            v-if="action(p.key)"
            class="mt-auto space-y-1.5"
          >
            <UButton
              block
              :color="action(p.key)!.primary ? 'primary' : 'neutral'"
              :variant="action(p.key)!.primary ? 'solid' : 'outline'"
              :label="action(p.key)!.label"
              :disabled="action(p.key)!.disabled"
              :loading="!!busy && busy === p.key"
              @click="action(p.key)!.onClick?.()"
            />
            <p
              v-if="action(p.key)!.note"
              class="text-xs text-toned"
            >
              {{ action(p.key)!.note }}
            </p>
          </div>
        </div>
      </div>
    </template>
    <template #footer>
      <p class="text-sm text-toned flex-1">
        You confirm and pay in Stripe; Heedpilot never sees your card.
      </p>
      <UButton
        to="/pricing"
        target="_blank"
        variant="link"
        trailing-icon="i-lucide-external-link"
        label="Every feature, side by side"
      />
    </template>
  </UModal>
</template>
