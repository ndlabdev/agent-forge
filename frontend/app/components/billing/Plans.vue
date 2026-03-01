<script setup lang="ts">
const props = defineProps<{
  currentTier: string
}>()

const plans = computed(() => [
  {
    name: 'Free',
    price: '$0',
    period: 'forever',
    badge: props.currentTier === 'free',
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
    badge: props.currentTier === 'pro',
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
    badge: props.currentTier === 'business',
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
</template>
