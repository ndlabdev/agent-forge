// The plans, as the billing page and the landing page show them — one source
// (docs/LANDING_PLAN.md §2.5). Prices must match backend PLAN_CONFIG and the
// Stripe prices; credits come from TIER_CREDITS. See docs/PRICING.md.
import { TIER_CREDITS } from '~/utils/constants'

export const PLAN_KEYS = ['free', 'pro', 'business'] as const
export type PlanKey = typeof PLAN_KEYS[number]

export interface PlanFeatureItem {
  icon: string
  label: string
  iconClass: string
}

export interface PlanFeatureGroup {
  title: string
  items: PlanFeatureItem[]
}

export interface Plan {
  key: PlanKey
  name: string
  desc: string
  price: string
  period: string
  icon: string
  highlight: boolean
  credits: string
  creditsNote: string
  // Plain-language equivalent ("~13 Sonnet runs/day or ~40 Flash runs/day"),
  // shown under the credits callout so users can map abstract credits to
  // concrete usage. See docs/PRICING.md.
  creditsHint: string
  inheritsFrom: PlanKey | null
  featureGroups: PlanFeatureGroup[]
}

export const PLANS: Plan[] = [
  {
    key: 'free',
    name: 'Free',
    desc: 'Explore the platform at your own pace',
    price: '$0',
    period: 'forever',
    icon: 'i-lucide-circle-user',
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
          { icon: 'i-lucide-users', label: 'Organizations with roles (Owner/Admin/Member/Viewer)', iconClass: 'text-cyan-500' }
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
]
