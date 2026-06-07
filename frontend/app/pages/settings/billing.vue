<script setup lang="ts">
import { useCreditsQuery } from '~/queries/useCredits'
import { useUserQuery } from '~/queries/useUser'
import { useCheckoutMutation } from '~/queries/useBilling'
import { useCurrentOrgQuery, useOrgCheckoutMutation } from '~/queries/useOrg'
import { queryKeys } from '~/queries/keys'

definePageMeta({ middleware: 'auth' })

const { refetch } = useCreditsQuery()
const { data: userData, isLoading } = useUserQuery()
const tier = computed(() => userData.value?.data?.tier ?? 'free')
const { data: orgData } = useCurrentOrgQuery()
const org = computed(() => orgData.value?.data ?? null)
const isOrgOwner = computed(() => org.value && org.value.owner_id === userData.value?.data?.id)
const toast = useToast()
const route = useRoute()
const queryClient = useQueryClient()

onMounted(() => {
  const checkout = route.query.checkout as string | undefined
  const subscription = route.query.subscription as string | undefined

  if (checkout === 'success') {
    toast.add({ title: 'Payment successful!', description: 'Credits have been added to your account.', color: 'success' })
    refetch()
    // Also refresh the org balance — an org credit-pack purchase tops up the
    // org pool, which useCreditsQuery (personal) doesn't cover.
    queryClient.invalidateQueries({ queryKey: queryKeys.org.current })
    navigateTo('/settings/billing', { replace: true })
  } else if (checkout === 'cancel') {
    toast.add({ title: 'Checkout cancelled', description: 'No charges were made.', color: 'neutral' })
    navigateTo('/settings/billing', { replace: true })
  } else if (subscription === 'success') {
    toast.add({ title: 'Subscription activated!', description: 'Your plan has been upgraded.', color: 'success' })
    queryClient.invalidateQueries({ queryKey: queryKeys.user.me })
    queryClient.invalidateQueries({ queryKey: queryKeys.billing.subscription })
    navigateTo('/settings/billing', { replace: true })
  } else if (subscription === 'cancel') {
    toast.add({ title: 'Subscription cancelled', description: 'No changes were made.', color: 'neutral' })
    navigateTo('/settings/billing', { replace: true })
  }
})

// Personal checkout
const { mutate: personalCheckout, isPending: isPersonalCheckingOut } = useCheckoutMutation()
const personalCheckingOutPack = ref<string | null>(null)

// Org checkout
const { mutate: orgCheckout, isPending: isOrgCheckingOut } = useOrgCheckoutMutation()
const orgCheckingOutPack = ref<string | null>(null)

// Active target
const creditTarget = ref('personal')

const isCheckingOut = computed(() =>
  creditTarget.value === 'organization' ? isOrgCheckingOut.value : isPersonalCheckingOut.value
)
const checkingOutPack = computed(() =>
  creditTarget.value === 'organization' ? orgCheckingOutPack.value : personalCheckingOutPack.value
)

function buyPack(pack: string) {
  if (creditTarget.value === 'organization') {
    orgCheckingOutPack.value = pack
    orgCheckout(pack, {
      onSuccess: (res) => {
        if (res.data?.url) window.location.href = res.data.url
      },
      onError: (err: unknown) => {
        toast.add({ title: 'Checkout failed', description: getErrorMessage(err, 'Please try again.'), color: 'error' })
        orgCheckingOutPack.value = null
      }
    })
  } else {
    personalCheckingOutPack.value = pack
    personalCheckout(pack, {
      onSuccess: (res) => {
        if (res.data?.url) window.location.href = res.data.url
      },
      onError: (err: unknown) => {
        toast.add({ title: 'Checkout failed', description: getErrorMessage(err, 'Please try again.'), color: 'error' })
        personalCheckingOutPack.value = null
      }
    })
  }
}
</script>

<template>
  <UDashboardPanel id="billing">
    <template #header>
      <UDashboardNavbar title="Plans & Billing">
        <template #leading>
          <UDashboardSidebarCollapse />
        </template>
        <template #right>
          <UButton
            to="/settings"
            icon="i-lucide-arrow-left"
            color="neutral"
            variant="ghost"
            size="sm"
          >
            Settings
          </UButton>
        </template>
      </UDashboardNavbar>
    </template>

    <template #body>
      <div class="max-w-5xl space-y-6">
        <!-- Skeleton -->
        <template v-if="isLoading">
          <div class="grid grid-cols-1 sm:grid-cols-2 gap-4">
            <USkeleton class="h-28 rounded-xl" />
            <USkeleton class="h-28 rounded-xl" />
          </div>
          <div class="grid grid-cols-1 sm:grid-cols-3 gap-4">
            <USkeleton
              v-for="i in 3"
              :key="i"
              class="h-40 rounded-xl"
            />
          </div>
        </template>

        <template v-else>
          <!-- Overview -->
          <div class="grid grid-cols-1 sm:grid-cols-2 gap-4">
            <BillingBalanceCard />
            <BillingCurrentPlan :tier="tier" />
          </div>

          <!-- Plans -->
          <BillingPlans :current-tier="tier" />

          <!-- Buy Credits (unified personal + org) -->
          <BillingCreditPacks
            v-model:target="creditTarget"
            :checking-out="isCheckingOut"
            :checking-out-pack="checkingOutPack"
            :org="org"
            :is-org-owner="!!isOrgOwner"
            @buy="buyPack"
          />

          <!-- Model Pricing -->
          <BillingModelPricing />

          <!-- Transactions -->
          <BillingTransactionHistory />

          <!-- FAQ -->
          <BillingFAQ />
        </template>
      </div>
    </template>
  </UDashboardPanel>
</template>
