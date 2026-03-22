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

interface FeatureItem {
  icon: string
  label: string
  iconClass: string
}

interface FeatureGroup {
  title: string
  items: FeatureItem[]
}

interface Plan {
  key: PlanKey
  name: string
  desc: string
  price: string
  period: string
  icon: string
  isCurrent: boolean
  highlight: boolean
  credits: string
  creditsNote: string
  featureGroups: FeatureGroup[]
}

const plans = computed<Plan[]>(() => [
  {
    key: 'free',
    name: 'Free',
    desc: 'Explore the platform at your own pace',
    price: '$0',
    period: 'forever',
    icon: 'i-lucide-circle-user',
    isCurrent: props.currentTier === 'free',
    highlight: false,
    credits: '100',
    creditsNote: 'one-time',
    featureGroups: [
      {
        title: 'Models',
        items: [
          { icon: 'i-lucide-sparkles', label: 'Gemini 2.5 Flash', iconClass: 'text-violet-500' }
        ]
      },
      {
        title: 'Execution',
        items: [
          { icon: 'i-lucide-layers', label: '3 concurrent runs', iconClass: 'text-blue-500' },
          { icon: 'i-lucide-gauge', label: '10 runs / minute', iconClass: 'text-blue-500' }
        ]
      },
      {
        title: 'Platform',
        items: [
          { icon: 'i-lucide-wrench', label: '16 built-in tools', iconClass: 'text-cyan-500' },
          { icon: 'i-lucide-book-open', label: 'Knowledge Bases (RAG)', iconClass: 'text-cyan-500' },
          { icon: 'i-lucide-clock', label: 'Schedules & Workflows', iconClass: 'text-cyan-500' },
          { icon: 'i-lucide-store', label: 'Marketplace access', iconClass: 'text-cyan-500' }
        ]
      },
      {
        title: 'Support',
        items: [
          { icon: 'i-lucide-message-circle', label: 'Community support', iconClass: 'text-muted' }
        ]
      }
    ]
  },
  {
    key: 'pro',
    name: 'Pro',
    desc: 'More models, faster execution, full toolkit',
    price: '$24',
    period: '/mo',
    icon: 'i-lucide-crown',
    isCurrent: props.currentTier === 'pro',
    highlight: true,
    credits: '600',
    creditsNote: '/month',
    featureGroups: [
      {
        title: 'Models',
        items: [
          { icon: 'i-lucide-sparkles', label: 'GPT-4o, Sonnet 4.6, Gemini 2.5 Pro', iconClass: 'text-violet-500' },
          { icon: 'i-lucide-route', label: 'Smart auto model routing', iconClass: 'text-amber-500' }
        ]
      },
      {
        title: 'Execution',
        items: [
          { icon: 'i-lucide-layers', label: '10 concurrent runs', iconClass: 'text-blue-500' },
          { icon: 'i-lucide-zap', label: 'Priority queue', iconClass: 'text-amber-500' }
        ]
      },
      {
        title: 'Platform',
        items: [
          { icon: 'i-lucide-wrench', label: '16 built-in + custom tools', iconClass: 'text-cyan-500' },
          { icon: 'i-lucide-book-open', label: 'Knowledge Bases (RAG)', iconClass: 'text-cyan-500' },
          { icon: 'i-lucide-clock', label: 'Schedules & Workflows', iconClass: 'text-cyan-500' },
          { icon: 'i-lucide-flask-conical', label: 'Prompt A/B testing', iconClass: 'text-orange-500' },
          { icon: 'i-lucide-bell', label: 'Monitoring & alerts', iconClass: 'text-orange-500' },
          { icon: 'i-lucide-plug', label: 'MCP server integrations', iconClass: 'text-orange-500' }
        ]
      },
      {
        title: 'Support',
        items: [
          { icon: 'i-lucide-mail', label: 'Email support', iconClass: 'text-emerald-500' }
        ]
      }
    ]
  },
  {
    key: 'business',
    name: 'Business',
    desc: 'Full power for teams at production scale',
    price: '$59',
    period: '/mo',
    icon: 'i-lucide-gem',
    isCurrent: props.currentTier === 'business',
    highlight: false,
    credits: '1,800',
    creditsNote: '/month',
    featureGroups: [
      {
        title: 'Models',
        items: [
          { icon: 'i-lucide-sparkles', label: 'All models incl. Opus 4.6', iconClass: 'text-violet-500' },
          { icon: 'i-lucide-route', label: 'Smart auto model routing', iconClass: 'text-amber-500' }
        ]
      },
      {
        title: 'Execution',
        items: [
          { icon: 'i-lucide-infinity', label: '100 concurrent runs', iconClass: 'text-blue-500' },
          { icon: 'i-lucide-server', label: 'Dedicated workers', iconClass: 'text-indigo-500' }
        ]
      },
      {
        title: 'Platform',
        items: [
          { icon: 'i-lucide-wrench', label: '16 built-in + custom tools', iconClass: 'text-cyan-500' },
          { icon: 'i-lucide-book-open', label: 'Knowledge Bases (RAG)', iconClass: 'text-cyan-500' },
          { icon: 'i-lucide-clock', label: 'Schedules & Workflows', iconClass: 'text-cyan-500' },
          { icon: 'i-lucide-flask-conical', label: 'Prompt A/B testing', iconClass: 'text-orange-500' },
          { icon: 'i-lucide-bell', label: 'Monitoring & alerts', iconClass: 'text-orange-500' },
          { icon: 'i-lucide-plug', label: 'MCP server integrations', iconClass: 'text-orange-500' },
          { icon: 'i-lucide-brain', label: 'Fine-tuning (OpenAI)', iconClass: 'text-rose-500' }
        ]
      },
      {
        title: 'Developer & Support',
        items: [
          { icon: 'i-lucide-code', label: 'REST API with scoped keys', iconClass: 'text-emerald-500' },
          { icon: 'i-lucide-webhook', label: 'Webhooks & callbacks', iconClass: 'text-emerald-500' },
          { icon: 'i-lucide-headset', label: 'Priority support', iconClass: 'text-emerald-500' }
        ]
      }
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
          <div class="flex items-baseline gap-0.5 mt-4 mb-4">
            <span class="text-3xl font-extrabold tabular-nums tracking-tight">{{ plan.price }}</span>
            <span class="text-xs text-muted font-medium">{{ plan.period }}</span>
          </div>

          <!-- Credits Callout -->
          <div
            class="flex items-center gap-3 rounded-lg px-3.5 py-2.5 mb-5"
            :class="plan.highlight
              ? 'bg-primary/8 border border-primary/15'
              : 'bg-muted/30 border border-default'"
          >
            <UIcon
              name="i-lucide-coins"
              class="size-4 shrink-0"
              :class="plan.highlight ? 'text-primary' : 'text-amber-500'"
            />
            <div class="flex items-baseline gap-1.5">
              <span
                class="text-base font-bold tabular-nums"
                :class="plan.highlight ? 'text-primary' : ''"
              >
                {{ plan.credits }}
              </span>
              <span class="text-[11px] text-muted font-medium">credits {{ plan.creditsNote }}</span>
            </div>
          </div>

          <!-- Feature Groups -->
          <div class="space-y-3.5 flex-1">
            <div
              v-for="group in plan.featureGroups"
              :key="group.title"
            >
              <p class="text-[10px] font-semibold uppercase tracking-wider text-muted/70 mb-1.5 px-0.5">
                {{ group.title }}
              </p>
              <ul class="space-y-1.5">
                <li
                  v-for="feature in group.items"
                  :key="feature.label"
                  class="flex items-center gap-2"
                >
                  <UIcon
                    :name="feature.icon"
                    class="size-3.5 shrink-0"
                    :class="feature.iconClass"
                  />
                  <span class="text-xs text-muted leading-snug">{{ feature.label }}</span>
                </li>
              </ul>
            </div>
          </div>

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
