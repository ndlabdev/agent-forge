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
    onError: (err: any) => {
      toast.add({ title: 'Checkout failed', description: err?.data?.detail || 'Please try again.', color: 'error' })
      checkingOutPack.value = null
    }
  })
}

const stripeConfigured = computed(() => true) // Backend returns 503 if not configured

const pricingModels = [
  {
    name: 'Haiku 4.5',
    cost: 1,
    speed: 'Fastest',
    icon: 'i-lucide-zap',
    iconBg: 'bg-emerald-100 dark:bg-emerald-900/30',
    iconColor: 'text-emerald-600 dark:text-emerald-400',
    desc: 'Quick tasks, simple queries'
  },
  {
    name: 'Sonnet 4.6',
    cost: 3,
    speed: 'Balanced',
    icon: 'i-lucide-brain',
    iconBg: 'bg-blue-100 dark:bg-blue-900/30',
    iconColor: 'text-blue-600 dark:text-blue-400',
    desc: 'Most tasks, good balance'
  },
  {
    name: 'Opus 4.6',
    cost: 15,
    speed: 'Smartest',
    icon: 'i-lucide-sparkles',
    iconBg: 'bg-violet-100 dark:bg-violet-900/30',
    iconColor: 'text-violet-600 dark:text-violet-400',
    desc: 'Complex analysis, research'
  }
]

const creditPacks = [
  { key: '100', amount: 100, price: '$5', perCredit: '$0.050', savings: '' },
  { key: '500', amount: 500, price: '$22', perCredit: '$0.044', savings: 'Save 12%' },
  { key: '1500', amount: 1500, price: '$55', perCredit: '$0.037', savings: 'Save 27%' }
]

const plans = computed(() => [
  {
    name: 'Free',
    price: '$0',
    period: 'forever',
    badge: tier.value === 'free',
    highlight: false,
    features: [
      { text: '100 credits to start', included: true },
      { text: 'Haiku 4.5 model', included: true },
      { text: '3 concurrent runs', included: true },
      { text: 'Web Search & Scrape tools', included: true },
      { text: 'Community support', included: true },
      { text: 'Sonnet & Opus models', included: false },
      { text: 'Auto model routing', included: false },
      { text: 'API access', included: false }
    ],
    color: 'border-gray-200 dark:border-gray-800'
  },
  {
    name: 'Pro',
    price: '$24',
    period: '/month',
    badge: tier.value === 'pro',
    highlight: true,
    features: [
      { text: '600 credits/month included', included: true },
      { text: 'Haiku 4.5 + Sonnet 4.6 models', included: true },
      { text: '10 concurrent runs', included: true },
      { text: 'All 5 tools included', included: true },
      { text: 'Smart auto model routing', included: true },
      { text: 'Priority queue processing', included: true },
      { text: 'Email support', included: true },
      { text: 'Opus model & API access', included: false }
    ],
    color: 'border-blue-200 dark:border-blue-800'
  },
  {
    name: 'Business',
    price: '$59',
    period: '/month',
    badge: tier.value === 'business',
    highlight: false,
    features: [
      { text: '1,800 credits/month included', included: true },
      { text: 'All models including Opus 4.6', included: true },
      { text: 'Unlimited concurrent runs', included: true },
      { text: 'All tools + custom HTTP requests', included: true },
      { text: 'Smart auto model routing', included: true },
      { text: 'Priority queue + dedicated workers', included: true },
      { text: 'REST API access with API keys', included: true },
      { text: 'Priority support + onboarding', included: true }
    ],
    color: 'border-violet-200 dark:border-violet-800'
  }
])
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
        <div>
          <h2 class="text-base font-semibold mb-3 sm:mb-4">
            Credit Packs
          </h2>
          <div class="grid grid-cols-1 sm:grid-cols-3 gap-3 sm:gap-4">
            <div
              v-for="pack in creditPacks"
              :key="pack.amount"
              class="relative flex items-center sm:flex-col sm:items-start gap-4 sm:gap-0 rounded-xl border border-gray-200 dark:border-gray-800 bg-white dark:bg-gray-900 p-4 sm:p-5 transition-shadow hover:shadow-md"
            >
              <span
                v-if="pack.savings"
                class="absolute -top-2 right-3 sm:right-4 px-2 py-0.5 text-xs font-semibold bg-emerald-500 text-white rounded-full"
              >
                {{ pack.savings }}
              </span>
              <div class="flex items-center justify-center w-11 h-11 rounded-xl bg-amber-100 dark:bg-amber-900/30 sm:mb-3 shrink-0">
                <UIcon
                  name="i-lucide-package"
                  class="w-5 h-5 text-amber-600 dark:text-amber-400"
                />
              </div>
              <div class="flex-1 sm:flex-none">
                <p class="text-sm font-semibold">
                  {{ pack.amount.toLocaleString() }} Credits
                </p>
                <div class="flex items-baseline gap-1.5 mt-1">
                  <span class="text-xl sm:text-2xl font-bold tabular-nums">{{ pack.price }}</span>
                  <span class="text-xs text-muted">{{ pack.perCredit }}/credit</span>
                </div>
              </div>
              <button
                class="sm:mt-3 sm:w-full px-4 py-2 rounded-lg text-sm font-medium transition-colors cursor-pointer"
                :class="isCheckingOut && checkingOutPack === pack.key
                  ? 'bg-amber-500 text-white opacity-70'
                  : 'bg-amber-500 hover:bg-amber-600 text-white'"
                :disabled="isCheckingOut"
                @click="buyPack(pack.key)"
              >
                <span v-if="isCheckingOut && checkingOutPack === pack.key" class="flex items-center justify-center gap-2">
                  <UIcon name="i-lucide-loader-2" class="w-4 h-4 animate-spin" />
                  Redirecting...
                </span>
                <span v-else>Buy Now</span>
              </button>
            </div>
          </div>
        </div>

        <!-- Credit Pricing per Model -->
        <div>
          <h2 class="text-base font-semibold mb-3 sm:mb-4">
            Credit Cost per Model
          </h2>
          <div class="grid grid-cols-1 sm:grid-cols-3 gap-3 sm:gap-4">
            <div
              v-for="model in pricingModels"
              :key="model.name"
              class="flex sm:flex-col items-center sm:items-start gap-4 sm:gap-0 rounded-xl border border-gray-200 dark:border-gray-800 bg-white dark:bg-gray-900 p-4 sm:p-5 transition-shadow hover:shadow-md"
            >
              <div
                class="flex items-center justify-center w-11 h-11 rounded-xl sm:mb-4 shrink-0"
                :class="model.iconBg"
              >
                <UIcon
                  :name="model.icon"
                  class="w-5 h-5"
                  :class="model.iconColor"
                />
              </div>
              <div class="flex-1 sm:flex-none">
                <p class="text-sm font-semibold">
                  {{ model.name }}
                </p>
                <p class="text-xs text-muted mt-0.5">
                  {{ model.desc }}
                </p>
                <div class="flex items-baseline gap-1 mt-2 sm:mt-3">
                  <span class="text-xl sm:text-2xl font-bold tabular-nums">{{ model.cost }}</span>
                  <span class="text-xs text-muted">credit{{ model.cost > 1 ? 's' : '' }} / run</span>
                </div>
              </div>
              <span class="self-start sm:self-auto inline-block mt-0 sm:mt-2 text-xs font-medium px-2 py-0.5 rounded-full bg-gray-100 dark:bg-gray-800 text-muted">
                {{ model.speed }}
              </span>
            </div>
          </div>
        </div>

        <!-- Plans -->
        <div>
          <h2 class="text-base font-semibold mb-3 sm:mb-4">
            Choose Your Plan
          </h2>
          <div class="grid grid-cols-1 sm:grid-cols-3 gap-3 sm:gap-4">
            <div
              v-for="plan in plans"
              :key="plan.name"
              class="relative flex flex-col rounded-xl border-2 bg-white dark:bg-gray-900 p-5 sm:p-6 transition-shadow hover:shadow-md"
              :class="[
                plan.highlight ? 'border-primary-500 dark:border-primary-400 shadow-md' : plan.badge ? 'border-primary-500/50 dark:border-primary-500/30 shadow-sm' : plan.color
              ]"
            >
              <!-- Badges -->
              <span
                v-if="plan.badge"
                class="absolute -top-2.5 left-4 px-2.5 py-0.5 text-xs font-semibold bg-primary-500 text-white rounded-full"
              >
                Current
              </span>
              <span
                v-if="plan.highlight && !plan.badge"
                class="absolute -top-2.5 left-4 px-2.5 py-0.5 text-xs font-semibold bg-primary-500 text-white rounded-full"
              >
                Popular
              </span>

              <!-- Plan name + price -->
              <div class="mb-4">
                <p class="text-lg font-bold">
                  {{ plan.name }}
                </p>
                <div class="flex items-baseline gap-1 mt-2">
                  <span class="text-3xl font-bold tabular-nums">{{ plan.price }}</span>
                  <span class="text-sm text-muted">{{ plan.period }}</span>
                </div>
              </div>

              <USeparator class="mb-4" />

              <!-- Features -->
              <ul class="space-y-2.5 flex-1">
                <li
                  v-for="feature in plan.features"
                  :key="feature.text"
                  class="flex items-start gap-2 text-sm"
                  :class="feature.included ? '' : 'text-muted/50'"
                >
                  <UIcon
                    :name="feature.included ? 'i-lucide-check' : 'i-lucide-x'"
                    class="w-4 h-4 shrink-0 mt-0.5"
                    :class="feature.included ? 'text-primary-500' : 'text-gray-300 dark:text-gray-600'"
                  />
                  <span :class="feature.included ? 'text-muted' : 'line-through'">
                    {{ feature.text }}
                  </span>
                </li>
              </ul>

              <!-- CTA -->
              <button
                disabled
                class="mt-5 w-full py-2.5 rounded-lg text-sm font-semibold text-center transition-colors cursor-not-allowed"
                :class="plan.highlight
                  ? 'bg-primary-500 text-white opacity-60'
                  : 'bg-gray-100 dark:bg-gray-800 text-muted opacity-60'"
              >
                {{ plan.badge ? 'Current Plan' : 'Coming Soon' }}
              </button>
            </div>
          </div>
        </div>

        <!-- Transaction History -->
        <BillingTransactionHistory />
      </div>
    </template>
  </UDashboardPanel>
</template>
