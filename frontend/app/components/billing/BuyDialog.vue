<script setup lang="ts">
import type { BillingSummary } from '~/types/billing'
import { dollars } from '~/utils/billing'

/** Buying a pack (docs/BILLING_PLAN.md S6, S7): for you or the organization
 * the page shows; paid in Stripe's checkout, credited when Stripe confirms. */
const props = defineProps<{ summary: BillingSummary, busy?: string | null }>()
const open = defineModel<boolean>('open', { default: false })
defineEmits<{ buy: [pack: string] }>()

const base = computed(() => {
  const first = props.summary.packs[0]
  return first ? first.price_cents / first.credits : 0
})
const packs = computed(() => props.summary.packs.map((p, i) => {
  const perCredit = p.price_cents / p.credits
  const save = Math.round(base.value * p.credits - p.price_cents)
  return { ...p, perCredit, save, best: i === props.summary.packs.length - 1, popular: i === 1 }
}))
const forWhom = computed(() => props.summary.space === 'org' ? props.summary.org?.name : null)
</script>

<template>
  <UModal
    v-model:open="open"
    :title="forWhom ? `Buy credits for ${forWhom}` : 'Buy credits'"
    :description="forWhom ? `They go to ${forWhom}'s balance, which its agents' runs spend. They don't expire.` : 'They go to your balance and don\'t expire.'"
    :ui="{ content: 'sm:max-w-3xl' }"
  >
    <template #body>
      <div
        class="primary-aa grid gap-3 sm:grid-cols-3"
        data-testid="billing-packs"
      >
        <div
          v-for="p in packs"
          :key="p.key"
          class="rounded-xl border p-4 flex flex-col gap-2"
          :class="p.popular ? 'border-primary border-2' : 'border-default'"
        >
          <p class="text-2xl font-bold tabular-nums text-highlighted">
            {{ p.credits.toLocaleString() }} <span class="text-sm font-normal text-toned">credits</span>
          </p>
          <p class="text-sm text-toned tabular-nums">
            {{ dollars(p.price_cents) }} · ${{ (p.perCredit / 100).toFixed(3) }} a credit
          </p>
          <p
            class="text-xs font-medium text-highlighted min-h-4"
          >
            <template v-if="p.save > 0">
              Saves {{ dollars(p.save) }}{{ p.best ? ' · the best price' : '' }}
            </template>
          </p>
          <UButton
            block
            :color="p.popular ? 'primary' : 'neutral'"
            :variant="p.popular ? 'solid' : 'outline'"
            :label="`Buy for ${dollars(p.price_cents)}`"
            :loading="busy === p.key"
            :disabled="!!busy && busy !== p.key"
            class="mt-auto"
            @click="$emit('buy', p.key)"
          />
        </div>
      </div>
    </template>
    <template #footer>
      <p class="text-sm text-toned">
        You pay in Stripe; the credits are added as soon as Stripe confirms the payment, and the receipt is in Manage billing.
      </p>
    </template>
  </UModal>
</template>
