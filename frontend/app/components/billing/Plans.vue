<script setup lang="ts">
import { useSubscribeMutation } from '~/queries/useBilling'

const props = defineProps<{
  currentTier: string
}>()

const { mutate: subscribe, isPending } = useSubscribeMutation()
const subscribingPlan = ref<string | null>(null)
const toast = useToast()

const PLAN_KEYS = ['free', 'pro', 'business'] as const
type PlanKey = typeof PLAN_KEYS[number]

const plans = computed(() => [
  {
    key: 'free' as PlanKey,
    name: 'Free',
    desc: 'For getting started',
    price: '$0',
    period: 'forever',
    icon: 'i-lucide-circle-user',
    isCurrent: props.currentTier === 'free',
    highlight: false,
    features: [
      '100 credits to start',
      'Haiku 4.5 model',
      '3 concurrent runs',
      'Web Search & Scrape tools',
      'Community support'
    ]
  },
  {
    key: 'pro' as PlanKey,
    name: 'Pro',
    desc: 'For power users',
    price: '$24',
    period: '/mo',
    icon: 'i-lucide-crown',
    isCurrent: props.currentTier === 'pro',
    highlight: true,
    features: [
      'Everything in Free, plus:',
      '600 credits/month included',
      'Haiku + Sonnet 4.6 models',
      '10 concurrent runs',
      'All 5 tools included',
      'Smart auto model routing',
      'Priority queue',
      'Email support'
    ]
  },
  {
    key: 'business' as PlanKey,
    name: 'Business',
    desc: 'For teams & scale',
    price: '$59',
    period: '/mo',
    icon: 'i-lucide-gem',
    isCurrent: props.currentTier === 'business',
    highlight: false,
    features: [
      'Everything in Pro, plus:',
      '1,800 credits/month included',
      'All models incl. Opus 4.6',
      'Unlimited concurrent runs',
      'Custom HTTP requests',
      'Dedicated workers',
      'REST API + API keys',
      'Priority support'
    ]
  }
])

function getButtonLabel(key: PlanKey) {
  if (key === props.currentTier) return 'Current Plan'
  if (key === 'free') return 'Free Tier'
  const currentIdx = PLAN_KEYS.indexOf(props.currentTier as PlanKey)
  const planIdx = PLAN_KEYS.indexOf(key)
  return planIdx > currentIdx ? `Upgrade to ${key === 'pro' ? 'Pro' : 'Business'}` : 'Switch Plan'
}

function handleSubscribe(key: PlanKey) {
  if (key === 'free' || key === props.currentTier) return
  subscribingPlan.value = key
  subscribe(key, {
    onSuccess: (res) => {
      if (res.data?.url) {
        window.location.href = res.data.url
      }
    },
    onError: (err: unknown) => {
      toast.add({ title: 'Subscription failed', description: getErrorMessage(err, 'Please try again.'), color: 'error' })
      subscribingPlan.value = null
    }
  })
}
</script>

<template>
  <section class="space-y-4">
    <div class="px-1">
      <h2 class="text-sm font-semibold">
        Plans
      </h2>
      <p class="text-xs text-muted mt-0.5">
        Choose the plan that fits your workflow
      </p>
    </div>

    <div class="grid grid-cols-1 md:grid-cols-3 gap-4">
      <div
        v-for="plan in plans"
        :key="plan.key"
        class="relative flex flex-col rounded-xl border bg-default overflow-hidden transition-all"
        :class="[
          plan.highlight
            ? 'border-primary shadow-md shadow-primary/10 dark:shadow-primary/5'
            : plan.isCurrent
              ? 'border-primary/30'
              : 'border-default hover:border-primary/20'
        ]"
      >
        <!-- Highlight accent -->
        <div
          v-if="plan.highlight"
          class="h-1 bg-linear-to-r from-primary-400 to-primary-600"
        />

        <div class="flex flex-col flex-1 p-5">
          <!-- Header row -->
          <div class="flex items-center justify-between mb-3">
            <div class="flex items-center gap-2">
              <div
                class="flex items-center justify-center size-7 rounded-md shrink-0"
                :class="plan.highlight ? 'bg-primary/10' : 'bg-muted/50'"
              >
                <UIcon
                  :name="plan.icon"
                  class="size-3.5"
                  :class="plan.highlight ? 'text-primary' : 'text-muted'"
                />
              </div>
              <h3 class="text-sm font-bold">
                {{ plan.name }}
              </h3>
            </div>
            <UBadge
              v-if="plan.isCurrent"
              color="success"
              variant="subtle"
              size="xs"
            >
              Current
            </UBadge>
            <UBadge
              v-else-if="plan.highlight"
              color="primary"
              variant="subtle"
              size="xs"
            >
              Popular
            </UBadge>
          </div>

          <!-- Description -->
          <p class="text-xs text-muted">
            {{ plan.desc }}
          </p>

          <!-- Price -->
          <div class="flex items-baseline gap-0.5 mt-4 mb-5">
            <span class="text-3xl font-extrabold tabular-nums tracking-tight">{{ plan.price }}</span>
            <span class="text-xs text-muted font-medium">{{ plan.period }}</span>
          </div>

          <!-- Divider -->
          <div class="h-px bg-default mb-4" />

          <!-- Features -->
          <ul class="space-y-2 flex-1">
            <li
              v-for="(feature, i) in plan.features"
              :key="feature"
              class="flex items-start gap-2"
            >
              <UIcon
                v-if="i === 0 && plan.key !== 'free'"
                name="i-lucide-arrow-up-right"
                class="size-3.5 text-primary shrink-0 mt-0.5"
              />
              <UIcon
                v-else
                name="i-lucide-check"
                class="size-3.5 shrink-0 mt-0.5"
                :class="plan.highlight ? 'text-primary' : 'text-emerald-500 dark:text-emerald-400'"
              />
              <span
                class="text-xs leading-relaxed"
                :class="i === 0 && plan.key !== 'free' ? 'font-medium text-primary' : 'text-muted'"
              >
                {{ feature }}
              </span>
            </li>
          </ul>

          <!-- CTA -->
          <UButton
            block
            class="mt-5"
            :color="plan.highlight && !plan.isCurrent ? 'primary' : 'neutral'"
            :variant="plan.isCurrent ? 'outline' : plan.highlight ? 'solid' : 'soft'"
            size="sm"
            :disabled="plan.isCurrent || plan.key === 'free' || (isPending && subscribingPlan !== plan.key)"
            :loading="isPending && subscribingPlan === plan.key"
            @click="handleSubscribe(plan.key)"
          >
            {{ isPending && subscribingPlan === plan.key ? 'Redirecting...' : getButtonLabel(plan.key) }}
          </UButton>
        </div>
      </div>
    </div>
  </section>
</template>
