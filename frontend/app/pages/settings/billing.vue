<script setup lang="ts">
import type { PortalFlow } from '~/types/billing'
import { queryKeys } from '~/queries/keys'
import { useBillingSummaryQuery, useBuyCreditsMutation, useCheckoutOutcomeQuery, usePortalMutation, useSubscribeMutation } from '~/queries/useBilling'
import { goToStripe } from '~/utils/billing'
import { getErrorMessage } from '~/utils/error'

// docs/BILLING_PLAN.md, direction A: the account first (credits, pace, how
// long they last, the next ones), the plan in one card, where credits went,
// then the activity by day. Yours, or the organization's under Showing. Money
// moves only in Stripe; the page waits for Stripe's word before it says so.
const route = useRoute()
const router = useRouter()
const toast = useToast()
const queryClient = useQueryClient()

const summaryQ = useBillingSummaryQuery()
const summary = computed(() => summaryQ.data.value?.data)
const isOrg = computed(() => summary.value?.space === 'org')

const buyOpen = ref(false)
const plansOpen = ref(false)
const howOpen = ref(false)
const busy = ref<string | null>(null)
const portalBusy = computed(() => busy.value as PortalFlow | 'portal' | null)

const buy = useBuyCreditsMutation()
const subscribe = useSubscribeMutation()
const portal = usePortalMutation()

async function onBuy(pack: string) {
  busy.value = pack
  try {
    goToStripe((await buy.mutateAsync({ pack, org: isOrg.value })).data?.url)
  } catch (err: unknown) {
    busy.value = null
    toast.add({ title: 'Couldn\'t open the checkout', description: getErrorMessage(err, 'Nothing was charged.'), color: 'error' })
  }
}
async function onSubscribe(plan: 'pro' | 'business') {
  busy.value = plan
  try {
    goToStripe((await subscribe.mutateAsync({ plan, org: isOrg.value })).data?.url)
  } catch (err: unknown) {
    busy.value = null
    toast.add({ title: 'Couldn\'t start the plan', description: getErrorMessage(err, 'Nothing was charged.'), color: 'error' })
  }
}
async function onPortal(flow?: PortalFlow) {
  busy.value = flow ?? 'portal'
  try {
    const r = (await portal.mutateAsync({ flow, org: isOrg.value })).data
    if (r?.flow_unavailable) {
      toast.add({ title: 'Opening Manage billing', description: 'Stripe\'s settings don\'t allow going straight to that step: find it there.', color: 'neutral' })
    }
    goToStripe(r?.url)
  } catch (err: unknown) {
    busy.value = null
    toast.add({ title: 'Couldn\'t open Manage billing', description: getErrorMessage(err, ''), color: 'error' })
  }
}

// Back from Stripe. A pack: ask until the webhook has credited it (or Stripe
// says it didn't go through). A plan: its tier and first credits come by
// webhook too — refresh until the summary says it's billing. The query
// string is cleared at the end, so a reload doesn't repeat any of it.
const sessionId = ref<string | null>(null)
const returnKind = ref<'checkout' | 'subscription' | 'portal' | 'cancelled' | null>(null)
const outcomeQ = useCheckoutOutcomeQuery(sessionId)
const outcome = computed(() => outcomeQ.data.value?.data)
const waited = ref(0)
let timer: ReturnType<typeof setInterval> | null = null
// The outcome is asked for 2 minutes (useCheckoutOutcomeQuery); past that, say so.
const waitedTooLong = ref(false)
let outcomeTimer: ReturnType<typeof setTimeout> | null = null

onMounted(() => {
  const q = route.query
  if (q.checkout === 'success' && typeof q.session_id === 'string' && q.session_id.startsWith('cs_')) {
    sessionId.value = q.session_id
    returnKind.value = 'checkout'
    outcomeTimer = setTimeout(() => {
      waitedTooLong.value = true
    }, 120_000)
  } else if (q.subscription === 'success') {
    returnKind.value = 'subscription'
  } else if (q.portal === 'return') {
    returnKind.value = 'portal'
  } else if (q.checkout === 'cancel' || q.subscription === 'cancel') {
    returnKind.value = 'cancelled'
  }
  if (returnKind.value) {
    router.replace({ query: {} })
    queryClient.invalidateQueries({ queryKey: queryKeys.billing.all })
    queryClient.invalidateQueries({ queryKey: queryKeys.user.me })
  }
  if (returnKind.value === 'subscription') {
    timer = setInterval(() => {
      waited.value += 3
      if (summary.value?.plan.source === 'stripe' || waited.value >= 60) {
        if (timer) clearInterval(timer)
        return
      }
      summaryQ.refetch()
    }, 3000)
  }
})
onBeforeUnmount(() => {
  if (timer) clearInterval(timer)
  if (outcomeTimer) clearTimeout(outcomeTimer)
})
watch(() => outcome.value?.state, (state) => {
  if (state === 'credited') {
    queryClient.invalidateQueries({ queryKey: queryKeys.billing.all })
    queryClient.invalidateQueries({ queryKey: queryKeys.user.me })
  }
})

const banner = computed<{ tone: 'success' | 'warning' | 'neutral', title: string, text?: string, wait?: boolean } | null>(() => {
  switch (returnKind.value) {
    case 'checkout': {
      const o = outcome.value
      if (outcomeQ.isError.value) {
        return { tone: 'neutral', title: 'Couldn\'t check that payment', text: 'If Stripe charged you, the credits show in Credit activity below as soon as Stripe confirms it.' }
      }
      if (!o) return { tone: 'neutral', title: 'Checking the payment…', wait: true }
      if (o.state === 'pending' && waitedTooLong.value) {
        return { tone: 'warning', title: 'Paid, but the credits are taking longer than usual', text: 'Stripe confirmed the payment; they appear here as soon as its confirmation reaches Heedpilot. Nothing more to do.' }
      }
      if (o.state === 'credited') return { tone: 'success', title: `${(o.credits ?? 0).toLocaleString()} credits added`, text: o.balance != null ? `The balance is now ${o.balance.toLocaleString()}.` : undefined }
      if (o.state === 'pending') return { tone: 'neutral', title: 'Paid: adding the credits…', text: 'Stripe has confirmed the payment; the credits arrive in a few seconds.', wait: true }
      if (o.state === 'processing') return { tone: 'neutral', title: 'Your bank is still clearing the payment', text: 'The credits are added as soon as it clears; you can leave this page.' }
      return { tone: 'warning', title: 'The payment didn\'t go through', text: 'Nothing was charged and no credits were added.' }
    }
    case 'subscription':
      return summary.value?.plan.source === 'stripe'
        ? { tone: 'success', title: 'The plan has started', text: 'Its first credits are added once Stripe confirms the first payment.' }
        : waited.value >= 60
          ? { tone: 'neutral', title: 'Stripe is still confirming the plan', text: 'This page updates when it does; nothing more to do.' }
          : { tone: 'neutral', title: 'Starting the plan…', wait: true }
    case 'cancelled':
      return { tone: 'neutral', title: 'Nothing was bought', text: 'You left Stripe\'s checkout before paying.' }
    default:
      return null
  }
})
</script>

<template>
  <div class="space-y-6">
    <SettingsPageHeader
      title="Plan & credits"
      :description="isOrg
        ? `${summary?.org?.name}'s credits and plan: its agents' runs spend these.`
        : 'Your own credits and plan: your agents\' runs spend these.'"
      :scope="isOrg
        ? (summary?.can_manage ? 'You manage them as its owner' : `Its owner manages them; you see the balance${summary?.spending_scope === 'yours' ? ' and your own spending' : ' and spending'}`)
        : 'Only you'"
    />

    <UAlert
      v-if="banner"
      :color="banner.tone === 'success' ? 'success' : banner.tone === 'warning' ? 'warning' : 'neutral'"
      variant="subtle"
      :icon="banner.wait ? 'i-lucide-loader-circle' : banner.tone === 'success' ? 'i-lucide-circle-check' : banner.tone === 'warning' ? 'i-lucide-circle-alert' : 'i-lucide-info'"
      :title="banner.title"
      :description="banner.text"
      :ui="{ title: 'text-highlighted font-semibold', description: 'text-default opacity-100', icon: banner.wait ? 'animate-spin' : '' }"
      :close="!banner.wait"
      data-testid="billing-return"
      @update:open="returnKind = null"
    />

    <div
      v-if="summaryQ.isLoading.value"
      class="space-y-4"
    >
      <USkeleton class="h-36 rounded-xl" />
      <USkeleton class="h-24 rounded-xl" />
      <USkeleton class="h-48 rounded-xl" />
    </div>
    <UAlert
      v-else-if="summaryQ.isError.value || !summary"
      color="error"
      variant="subtle"
      title="Couldn't load your plan and credits"
      :actions="[{ label: 'Try again', color: 'neutral', variant: 'outline', onClick: () => { summaryQ.refetch() } }]"
    />
    <template v-else>
      <UAlert
        v-if="!summary.payments_enabled"
        color="neutral"
        variant="outline"
        icon="i-lucide-info"
        title="Payments aren't set up on this server"
        description="Buying credits and plans is off here. Credits and plans an admin gives still work."
        data-testid="billing-payments-off"
      />

      <BillingCredits
        :summary="summary"
        @buy="buyOpen = true"
        @how="howOpen = true"
      />
      <BillingPlanCard
        :summary="summary"
        :busy="portalBusy"
        @choose="plansOpen = true"
        @portal="onPortal"
      />
      <BillingWhereWent :summary="summary" />
      <BillingActivity :scope="summary.spending_scope" />

      <BillingBuyDialog
        v-model:open="buyOpen"
        :summary="summary"
        :busy="busy"
        @buy="onBuy"
      />
      <BillingPlansDialog
        v-model:open="plansOpen"
        :summary="summary"
        :busy="busy"
        @subscribe="onSubscribe"
        @portal="onPortal"
      />
      <BillingHowCredits v-model:open="howOpen" />
    </template>
  </div>
</template>
