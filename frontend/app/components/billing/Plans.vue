<script setup lang="ts">
import { useSubscribeMutation } from '~/queries/useBilling'
import { TIER_CREDITS } from '~/utils/constants'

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
  // Plain-language equivalent ("~13 Sonnet runs/day or ~40 Flash runs/day"),
  // shown under the credits callout so users can map abstract credits to
  // concrete usage. See docs/PRICING.md.
  creditsHint: string
  inheritsFrom: PlanKey | null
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
    credits: TIER_CREDITS.free.toLocaleString(),
    creditsNote: 'one-time',
    creditsHint: '≈ 50 Sonnet or 150 Flash runs',
    inheritsFrom: null,
    featureGroups: [
      {
        title: 'Models & execution',
        items: [
          { icon: 'i-lucide-sparkles', label: 'Gemini 3.5 Flash-Lite', iconClass: 'text-violet-500' },
          { icon: 'i-lucide-layers', label: '3 concurrent runs', iconClass: 'text-blue-500' },
          { icon: 'i-lucide-gauge', label: '10 runs / minute', iconClass: 'text-blue-500' }
        ]
      },
      {
        title: 'Multi-modal',
        items: [
          { icon: 'i-lucide-image', label: '1 image / run · up to 5MB', iconClass: 'text-pink-500' },
          { icon: 'i-lucide-wand-sparkles', label: 'AI image generation with your own OpenAI/Google key', iconClass: 'text-pink-500' }
        ]
      },
      {
        title: 'Core features',
        items: [
          { icon: 'i-lucide-message-square-text', label: 'Chat mode (multi-turn)', iconClass: 'text-cyan-500' },
          { icon: 'i-lucide-wrench', label: '16 built-in tools', iconClass: 'text-cyan-500' },
          { icon: 'i-lucide-book-open', label: 'Knowledge bases with cited answers', iconClass: 'text-cyan-500' },
          { icon: 'i-lucide-graduation-cap', label: 'Learned examples from your best runs', iconClass: 'text-cyan-500' },
          { icon: 'i-lucide-clock', label: 'Schedules & multi-step agents', iconClass: 'text-cyan-500' },
          { icon: 'i-lucide-shield-check', label: 'Approval gating (human-in-loop)', iconClass: 'text-cyan-500' },
          { icon: 'i-lucide-bug', label: 'Debug mode trace', iconClass: 'text-cyan-500' },
          { icon: 'i-lucide-store', label: 'Marketplace access', iconClass: 'text-cyan-500' },
          { icon: 'i-lucide-users', label: 'Org roles (Owner/Admin/Editor/Viewer)', iconClass: 'text-cyan-500' }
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
    credits: TIER_CREDITS.pro.toLocaleString(),
    creditsNote: '/month',
    creditsHint: '~13 Sonnet / 40 Flash runs per day',
    inheritsFrom: 'free',
    featureGroups: [
      {
        title: 'Models & execution',
        items: [
          { icon: 'i-lucide-sparkles', label: 'Claude Sonnet 5.5, Gemini 3.8 Flash, GPT-5.4 Mini', iconClass: 'text-violet-500' },
          { icon: 'i-lucide-route', label: 'Smart auto model routing', iconClass: 'text-amber-500' },
          { icon: 'i-lucide-layers', label: '10 concurrent runs', iconClass: 'text-blue-500' },
          { icon: 'i-lucide-zap', label: 'Priority queue', iconClass: 'text-amber-500' }
        ]
      },
      {
        title: 'Multi-modal',
        items: [
          { icon: 'i-lucide-image', label: '5 images / run · up to 10MB each', iconClass: 'text-pink-500' },
          { icon: 'i-lucide-wand-sparkles', label: '30 AI-generated images / day (2–3 credits each)', iconClass: 'text-pink-500' }
        ]
      },
      {
        title: 'Power features',
        items: [
          { icon: 'i-lucide-puzzle', label: 'Custom HTTP tools + Secrets vault', iconClass: 'text-orange-500' },
          { icon: 'i-lucide-plug', label: 'MCP server integrations', iconClass: 'text-orange-500' },
          { icon: 'i-lucide-flask-conical', label: 'Prompt A/B testing', iconClass: 'text-orange-500' },
          { icon: 'i-lucide-clipboard-check', label: 'Eval harness (golden tests)', iconClass: 'text-orange-500' },
          { icon: 'i-lucide-layers-2', label: 'Batch runs (up to 500 tasks)', iconClass: 'text-orange-500' },
          { icon: 'i-lucide-globe', label: 'Embeddable agent widget', iconClass: 'text-orange-500' },
          { icon: 'i-lucide-bell', label: 'Monitoring & alert rules', iconClass: 'text-orange-500' }
        ]
      },
      {
        title: 'Developer',
        items: [
          { icon: 'i-lucide-code', label: 'REST API with scoped platform keys', iconClass: 'text-emerald-500' },
          { icon: 'i-lucide-webhook', label: 'Webhooks & callbacks', iconClass: 'text-emerald-500' }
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
    credits: TIER_CREDITS.business.toLocaleString(),
    creditsNote: '/month',
    creditsHint: '~44 Sonnet / 133 Flash runs per day',
    inheritsFrom: 'pro',
    featureGroups: [
      {
        title: 'Models & execution',
        items: [
          { icon: 'i-lucide-sparkles', label: 'All models incl. Claude Opus 5.5', iconClass: 'text-violet-500' },
          { icon: 'i-lucide-infinity', label: '100 concurrent runs', iconClass: 'text-blue-500' },
          { icon: 'i-lucide-server', label: 'Dedicated workers (no queue contention)', iconClass: 'text-indigo-500' }
        ]
      },
      {
        title: 'Multi-modal',
        items: [
          { icon: 'i-lucide-image', label: '10 images / run · up to 20MB each', iconClass: 'text-pink-500' },
          { icon: 'i-lucide-wand-sparkles', label: '200 AI-generated images / day, incl. high quality', iconClass: 'text-pink-500' }
        ]
      },
      {
        title: 'Team & enterprise',
        items: [
          { icon: 'i-lucide-shield', label: 'Audit logs & activity feed', iconClass: 'text-rose-500' },
          { icon: 'i-lucide-headset', label: 'Priority support (SLA)', iconClass: 'text-emerald-500' }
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

// ── Comparison table ──────────────────────────────────────────

interface CompareRow {
  label: string
  free: string
  pro: string
  business: string
  highlight?: boolean
}

interface CompareCategory {
  title: string
  rows: CompareRow[]
}

const compareData: CompareCategory[] = [
  {
    title: 'Pricing',
    rows: [
      { label: 'Monthly price', free: 'Free', pro: '$24', business: '$59', highlight: true },
      { label: 'Credits', free: `${TIER_CREDITS.free.toLocaleString()} one-time`, pro: `${TIER_CREDITS.pro.toLocaleString()} / month`, business: `${TIER_CREDITS.business.toLocaleString()} / month`, highlight: true },
      { label: 'Approx. Sonnet runs / day', free: '— (one-time)', pro: '~13', business: '~44' },
      { label: 'Approx. Flash runs / day', free: '— (one-time)', pro: '~40', business: '~133' }
    ]
  },
  {
    title: 'AI Models',
    rows: [
      { label: 'Gemini 3.5 Flash-Lite', free: '✓', pro: '✓', business: '✓' },
      { label: 'Claude Sonnet 5.5, Gemini 3.8 Flash, GPT-5.4 Mini', free: '—', pro: '✓', business: '✓' },
      { label: 'Claude Opus 5.5 + GPT-5.1 reasoning', free: '—', pro: '—', business: '✓' },
      { label: 'Smart auto model routing', free: '—', pro: '✓', business: '✓' },
      { label: 'BYOK (bring your own API key)', free: '✓', pro: '✓', business: '✓' }
    ]
  },
  {
    title: 'Execution',
    rows: [
      { label: 'Concurrent runs', free: '3', pro: '10', business: '100' },
      { label: 'Run rate limit', free: '10/min', pro: '10/min', business: '10/min' },
      { label: 'Priority queue', free: '—', pro: '✓', business: '✓' },
      { label: 'Dedicated workers', free: '—', pro: '—', business: '✓' }
    ]
  },
  {
    title: 'Multi-modal (image attachments)',
    rows: [
      { label: 'Images per run', free: '1', pro: '5', business: '10' },
      { label: 'Max size per image', free: '5 MB', pro: '10 MB', business: '20 MB' },
      { label: 'PDF / TXT / CSV / MD attachments', free: '✓', pro: '✓', business: '✓' }
    ]
  },
  {
    title: 'AI image generation',
    rows: [
      { label: 'Generated images / day (platform keys)', free: '—', pro: '30', business: '200' },
      { label: 'Credits per image (low / standard / high)', free: '—', pro: '2 / 3 / —', business: '2 / 3 / 6' },
      { label: 'High-quality images', free: '—', pro: '—', business: '✓' },
      { label: 'Unlimited with your own OpenAI / Google key', free: '✓', pro: '✓', business: '✓' }
    ]
  },
  {
    title: 'Core platform',
    rows: [
      { label: 'Chat mode (multi-turn)', free: '✓', pro: '✓', business: '✓' },
      { label: '16 built-in tools', free: '✓', pro: '✓', business: '✓' },
      { label: 'Knowledge bases (hybrid search + reranking)', free: '✓', pro: '✓', business: '✓' },
      { label: 'Cited answers ([S1] sources)', free: '✓', pro: '✓', business: '✓' },
      { label: 'Learned examples (few-shot from 👍 runs)', free: '✓', pro: '✓', business: '✓' },
      { label: 'Schedules (cron)', free: '✓', pro: '✓', business: '✓' },
      { label: 'Multi-step agents', free: '✓', pro: '✓', business: '✓' },
      { label: 'Approval gating (human-in-loop)', free: '✓', pro: '✓', business: '✓' },
      { label: 'Debug mode trace', free: '✓', pro: '✓', business: '✓' },
      { label: 'Re-run failed runs', free: '✓', pro: '✓', business: '✓' },
      { label: 'Marketplace access', free: '✓', pro: '✓', business: '✓' },
      { label: 'Org roles (Owner/Admin/Editor/Viewer)', free: '✓', pro: '✓', business: '✓' }
    ]
  },
  {
    title: 'Power features',
    rows: [
      { label: 'Custom HTTP tools', free: '—', pro: '✓', business: '✓' },
      { label: 'Secrets vault ({{NAME}} resolution)', free: '—', pro: '✓', business: '✓' },
      { label: 'MCP server integrations', free: '—', pro: '✓', business: '✓' },
      { label: 'Prompt A/B testing', free: '—', pro: '✓', business: '✓' },
      { label: 'Eval harness (golden tests + LLM judge)', free: '—', pro: '✓', business: '✓' },
      { label: 'Batch runs (up to 500 tasks)', free: '—', pro: '✓', business: '✓' },
      { label: 'Embeddable agent widget', free: '—', pro: '✓', business: '✓' },
      { label: 'Monitoring & alert rules', free: '—', pro: '✓', business: '✓' }
    ]
  },
  {
    title: 'Developer',
    rows: [
      { label: 'REST API with scoped keys', free: '—', pro: '✓', business: '✓' },
      { label: 'WebSocket streaming', free: '—', pro: '✓', business: '✓' },
      { label: 'Webhooks & callbacks', free: '—', pro: '✓', business: '✓' },
      { label: 'Audit logs', free: '—', pro: '—', business: '✓' }
    ]
  },
  {
    title: 'Support',
    rows: [
      { label: 'Community support', free: '✓', pro: '✓', business: '✓' },
      { label: 'Email support', free: '—', pro: '✓', business: '✓' },
      { label: 'Priority support (SLA)', free: '—', pro: '—', business: '✓' }
    ]
  }
]

const compareOpen = ref(false)

function cellClass(val: string) {
  if (val === '✓') return 'text-emerald-500 font-semibold'
  if (val === '—') return 'text-muted/50'
  return 'tabular-nums font-medium'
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
            class="rounded-lg px-3.5 py-2.5 mb-4"
            :class="plan.highlight
              ? 'bg-primary/8 border border-primary/15'
              : 'bg-muted/30 border border-default'"
          >
            <div class="flex items-center gap-3">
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
            <p class="text-[10px] text-muted mt-1 pl-7">
              {{ plan.creditsHint }}
            </p>
          </div>

          <!-- Inheritance note (Pro/Business) -->
          <p
            v-if="plan.inheritsFrom"
            class="flex items-center gap-1.5 text-[11px] font-medium text-muted mb-3 px-0.5"
          >
            <UIcon
              name="i-lucide-corner-down-right"
              class="size-3 shrink-0"
            />
            Everything in {{ plan.inheritsFrom === 'free' ? 'Free' : 'Pro' }}, plus:
          </p>

          <!-- Feature Groups -->
          <div class="space-y-3 flex-1">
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

    <!-- Compare All Features -->
    <div class="rounded-xl border border-default bg-default overflow-hidden">
      <button
        class="flex items-center justify-between w-full px-5 py-3.5 text-left hover:bg-muted/30 transition-colors"
        @click="compareOpen = !compareOpen"
      >
        <div class="flex items-center gap-2.5">
          <UIcon
            name="i-lucide-table"
            class="size-4 text-muted"
          />
          <span class="text-sm font-semibold">
            Compare all features
          </span>
          <span class="text-xs text-muted">— side-by-side detail</span>
        </div>
        <UIcon
          name="i-lucide-chevron-down"
          class="size-4 text-muted transition-transform duration-200"
          :class="compareOpen ? 'rotate-180' : ''"
        />
      </button>

      <Transition
        enter-active-class="transition-all duration-200 ease-out"
        enter-from-class="opacity-0 max-h-0"
        enter-to-class="opacity-100 max-h-[3000px]"
        leave-active-class="transition-all duration-150 ease-in"
        leave-from-class="opacity-100 max-h-[3000px]"
        leave-to-class="opacity-0 max-h-0"
      >
        <div
          v-if="compareOpen"
          class="overflow-hidden"
        >
          <div class="border-t border-default overflow-x-auto">
            <table class="w-full text-xs">
              <thead class="bg-muted/30">
                <tr>
                  <th class="text-left font-semibold px-4 py-2.5 w-2/5">
                    Feature
                  </th>
                  <th class="font-semibold px-4 py-2.5 w-1/5">
                    Free
                  </th>
                  <th class="font-semibold px-4 py-2.5 w-1/5 bg-primary/5 text-primary">
                    Pro
                  </th>
                  <th class="font-semibold px-4 py-2.5 w-1/5">
                    Business
                  </th>
                </tr>
              </thead>
              <tbody>
                <template
                  v-for="cat in compareData"
                  :key="cat.title"
                >
                  <tr class="bg-muted/15">
                    <td
                      colspan="4"
                      class="px-4 py-2 text-[10px] font-bold uppercase tracking-wider text-muted"
                    >
                      {{ cat.title }}
                    </td>
                  </tr>
                  <tr
                    v-for="row in cat.rows"
                    :key="row.label"
                    class="border-t border-default"
                    :class="row.highlight ? 'bg-amber-50/30 dark:bg-amber-950/10' : ''"
                  >
                    <td class="px-4 py-2 text-muted">
                      {{ row.label }}
                    </td>
                    <td
                      class="px-4 py-2 text-center"
                      :class="cellClass(row.free)"
                    >
                      {{ row.free }}
                    </td>
                    <td
                      class="px-4 py-2 text-center bg-primary/5"
                      :class="cellClass(row.pro)"
                    >
                      {{ row.pro }}
                    </td>
                    <td
                      class="px-4 py-2 text-center"
                      :class="cellClass(row.business)"
                    >
                      {{ row.business }}
                    </td>
                  </tr>
                </template>
              </tbody>
            </table>
          </div>
        </div>
      </Transition>
    </div>
  </section>
</template>
