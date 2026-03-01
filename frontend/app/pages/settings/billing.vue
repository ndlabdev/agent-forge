<script setup lang="ts">
import { useCreditsQuery } from '~/queries/useCredits'
import { useUserQuery } from '~/queries/useUser'
import { useCheckoutMutation } from '~/queries/useBilling'

definePageMeta({ middleware: 'auth' })

const { data: credits, refetch, isFetching } = useCreditsQuery()
const { data: userData } = useUserQuery()
const tier = computed(() => userData.value?.data?.tier ?? 'free')
const toast = useToast()
const route = useRoute()

// Handle checkout callback
onMounted(() => {
  const checkout = route.query.checkout as string | undefined
  if (checkout === 'success') {
    toast.add({ title: 'Payment successful!', description: 'Credits have been added to your account.', color: 'success' })
    refetch()
    navigateTo('/settings/billing', { replace: true })
  } else if (checkout === 'cancel') {
    toast.add({ title: 'Checkout cancelled', description: 'No charges were made.', color: 'neutral' })
    navigateTo('/settings/billing', { replace: true })
  }
})

// Checkout
const { mutate: checkout, isPending: isCheckingOut } = useCheckoutMutation()
const checkingOutPack = ref<string | null>(null)

function buyPack(pack: string) {
  checkingOutPack.value = pack
  checkout(pack, {
    onSuccess: (res) => {
      if (res.data?.url) {
        window.location.href = res.data.url
      }
    },
    onError: (err: unknown) => {
      const msg = getErrorMessage(err, 'Please try again.')
      toast.add({ title: 'Checkout failed', description: msg, color: 'error' })
      checkingOutPack.value = null
    }
  })
}
</script>

<template>
  <UDashboardPanel id="billing">
    <template #header>
      <UDashboardNavbar title="Billing">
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
      <div class="max-w-3xl space-y-6 sm:space-y-8">
        <!-- Balance Hero -->
        <div class="relative overflow-hidden rounded-2xl bg-linear-to-br from-amber-500 to-orange-600 dark:from-amber-600 dark:to-orange-700 p-6 sm:p-8">
          <div class="absolute -top-12 -right-12 w-40 h-40 bg-white/10 rounded-full blur-2xl" />
          <div class="absolute bottom-0 left-1/3 w-32 h-32 bg-white/5 rounded-full blur-xl" />

          <div class="relative z-10">
            <div class="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
              <div>
                <p class="text-sm font-medium text-white/70">
                  Available Balance
                </p>
                <div class="flex items-baseline gap-2 mt-2">
                  <span class="text-4xl sm:text-5xl font-bold text-white tabular-nums">
                    {{ credits ?? 0 }}
                  </span>
                  <span class="text-base sm:text-lg text-white/60">credits</span>
                </div>
              </div>
              <div class="flex items-center gap-2">
                <button
                  class="inline-flex items-center justify-center w-9 h-9 rounded-lg bg-white/20 text-white hover:bg-white/30 transition-colors cursor-pointer"
                  :disabled="isFetching"
                  @click="() => refetch()"
                >
                  <UIcon
                    name="i-lucide-refresh-cw"
                    class="w-4 h-4"
                    :class="isFetching ? 'animate-spin' : ''"
                  />
                </button>
                <button
                  class="inline-flex items-center gap-2 px-4 py-2 rounded-lg bg-white/90 text-amber-700 font-semibold text-sm hover:bg-white transition-colors cursor-pointer"
                  :disabled="isCheckingOut"
                  @click="buyPack('500')"
                >
                  <UIcon
                    name="i-lucide-plus"
                    class="w-4 h-4"
                  />
                  Buy Credits
                </button>
              </div>
            </div>
          </div>
        </div>

        <!-- Credit Packs -->
        <BillingCreditPacks
          :checking-out="isCheckingOut"
          :checking-out-pack="checkingOutPack"
          @buy="buyPack"
        />

        <!-- Credit Pricing per Model -->
        <BillingModelPricing />

        <!-- Plans -->
        <BillingPlans :current-tier="tier" />

        <!-- Transaction History -->
        <BillingTransactionHistory />
      </div>
    </template>
  </UDashboardPanel>
</template>
