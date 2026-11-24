// The plans, as the billing page, the landing page and /pricing show them —
// one source (docs/LANDING_PLAN.md §2.5). The numbers come from
// plan-limits.json, which backend/tests/test_pricing_sync.py checks against
// the constants that enforce them. Every line here must be true of the app
// today: check the backend before adding one. See docs/PRICING.md.
import LIMITS from '~/utils/plan-limits.json'

export const PLAN_KEYS = ['free', 'pro', 'business'] as const
export type PlanKey = typeof PLAN_KEYS[number]

export const PLAN_LIMITS = LIMITS

/** A number as the pages print it — fixed to en-US so the prerendered page and the browser agree. */
export function formatPlanNumber(n: number): string {
  return n.toLocaleString('en-US')
}

function storage(mb: number): string {
  return mb >= 1000 ? `${formatPlanNumber(mb / 1000)} GB` : `${mb} MB`
}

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
  /** In US dollars a month. */
  priceValue: number
  price: string
  period: string
  icon: string
  highlight: boolean
  credits: string
  creditsNote: string
  // Plain-language equivalent of the credits, so they map to real use.
  creditsHint: string
  /** The few lines a pricing card shows (landing page, /pricing). */
  highlights: string[]
  inheritsFrom: PlanKey | null
  featureGroups: PlanFeatureGroup[]
}

const { free, pro, business } = LIMITS

export const PLANS: Plan[] = [
  {
    key: 'free',
    name: 'Free',
    desc: 'Explore the platform at your own pace',
    priceValue: free.price,
    price: `$${free.price}`,
    period: 'forever',
    icon: 'i-lucide-circle-user',
    highlight: false,
    credits: formatPlanNumber(free.credits),
    creditsNote: 'one-time',
    creditsHint: `≈ ${formatPlanNumber(free.credits)} runs on a fast model`,
    highlights: [
      'No credit card needed',
      'Fast models: Gemini Flash-Lite, Claude Haiku, GPT Luna',
      'Approvals, knowledge bases and schedules',
      'Teams with roles and a shared credit pool'
    ],
    inheritsFrom: null,
    featureGroups: [
      {
        title: 'Models & execution',
        items: [
          { icon: 'i-lucide-sparkles', label: 'Gemini 3.5 Flash-Lite, Claude Haiku 5.5, GPT-6 Luna', iconClass: 'text-violet-500' },
          { icon: 'i-lucide-layers', label: `${free.concurrentRuns} concurrent runs`, iconClass: 'text-blue-500' },
          { icon: 'i-lucide-gauge', label: `${free.runsPerMinute} runs / minute`, iconClass: 'text-blue-500' }
        ]
      },
      {
        title: 'Multi-modal',
        items: [
          { icon: 'i-lucide-image', label: `${free.imagesPerRun} image / run · up to ${free.imageSizeMb}MB`, iconClass: 'text-pink-500' },
          { icon: 'i-lucide-wand-sparkles', label: 'AI image generation with your own OpenAI/Google key', iconClass: 'text-pink-500' }
        ]
      },
      {
        title: 'Core features',
        items: [
          { icon: 'i-lucide-message-square-text', label: 'Chat mode (multi-turn)', iconClass: 'text-cyan-500' },
          { icon: 'i-lucide-wrench', label: '20+ built-in tools', iconClass: 'text-cyan-500' },
          { icon: 'i-lucide-book-open', label: `Knowledge bases with cited answers (${free.knowledgeBases} · ${storage(free.knowledgeStorageMb)})`, iconClass: 'text-cyan-500' },
          { icon: 'i-lucide-telescope', label: 'Deep Research (quick)', iconClass: 'text-cyan-500' },
          { icon: 'i-lucide-graduation-cap', label: 'Learned examples from your best runs', iconClass: 'text-cyan-500' },
          { icon: 'i-lucide-clock', label: 'Schedules & multi-step agents', iconClass: 'text-cyan-500' },
          { icon: 'i-lucide-shield-check', label: 'Approval gating (human-in-loop)', iconClass: 'text-cyan-500' },
          { icon: 'i-lucide-shield-alert', label: 'Guardrails: personal data, prompt injection, the rule of two, allowed destinations', iconClass: 'text-cyan-500' },
          { icon: 'i-lucide-network', label: 'Agent teams: agents that call agents, side by side', iconClass: 'text-cyan-500' },
          { icon: 'i-lucide-brain', label: 'Agent memory: notes and what it learns about each person', iconClass: 'text-cyan-500' },
          { icon: 'i-lucide-library', label: 'Prompt Library with versions', iconClass: 'text-cyan-500' },
          { icon: 'i-lucide-activity', label: 'Monitoring and analytics per agent', iconClass: 'text-cyan-500' },
          { icon: 'i-lucide-key-round', label: 'Encrypted secrets vault', iconClass: 'text-cyan-500' },
          { icon: 'i-lucide-bug', label: 'Debug mode trace', iconClass: 'text-cyan-500' },
          { icon: 'i-lucide-store', label: 'Gallery of ready-made agents', iconClass: 'text-cyan-500' },
          { icon: 'i-lucide-users', label: 'Organizations with roles (Owner/Admin/Member/Viewer)', iconClass: 'text-cyan-500' },
          { icon: 'i-lucide-scroll-text', label: 'Audit log', iconClass: 'text-cyan-500' }
        ]
      }
    ]
  },
  {
    key: 'pro',
    name: 'Pro',
    desc: 'Every model and the full toolkit',
    priceValue: pro.price,
    price: `$${pro.price}`,
    period: '/mo',
    icon: 'i-lucide-crown',
    highlight: true,
    credits: formatPlanNumber(pro.credits),
    creditsNote: '/month',
    creditsHint: `~${Math.floor(pro.credits / 30)} fast or ~${Math.floor(pro.credits / 90)} Sonnet runs a day`,
    highlights: [
      'Every model, incl. Claude Opus and Sonnet',
      'Your own HTTP tools and MCP servers',
      'A browser agent, runs on a whole list, a chat widget',
      'REST API, webhooks and an MCP server'
    ],
    inheritsFrom: 'free',
    featureGroups: [
      {
        title: 'Models & execution',
        items: [
          { icon: 'i-lucide-sparkles', label: 'Claude Sonnet 5.5 & Opus 5.5, GPT-6.1 Terra & GPT-6.2 Sol, Gemini 4 Hydrogen & Carbon', iconClass: 'text-violet-500' },
          { icon: 'i-lucide-route', label: 'Smart auto model routing', iconClass: 'text-amber-500' },
          { icon: 'i-lucide-layers', label: `${pro.concurrentRuns} concurrent runs`, iconClass: 'text-blue-500' }
        ]
      },
      {
        title: 'Multi-modal',
        items: [
          { icon: 'i-lucide-image', label: `${pro.imagesPerRun} images / run · up to ${pro.imageSizeMb}MB each`, iconClass: 'text-pink-500' },
          { icon: 'i-lucide-wand-sparkles', label: `${pro.generatedImagesPerDay} AI-generated images / day (2–3 credits each)`, iconClass: 'text-pink-500' }
        ]
      },
      {
        title: 'Power features',
        items: [
          { icon: 'i-lucide-mouse-pointer-click', label: 'Browser agent: acts on real websites', iconClass: 'text-orange-500' },
          { icon: 'i-lucide-clipboard-check', label: 'Evals: test cases, AI judge, test before saving', iconClass: 'text-orange-500' },
          { icon: 'i-lucide-wand-sparkles', label: 'Auto-Optimize: better instructions from failing tests and answers rated down', iconClass: 'text-orange-500' },
          { icon: 'i-lucide-puzzle', label: 'Custom HTTP tools', iconClass: 'text-orange-500' },
          { icon: 'i-lucide-plug', label: 'MCP server integrations', iconClass: 'text-orange-500' },
          { icon: 'i-lucide-layers-2', label: 'Run an agent on a list or spreadsheet (up to 2,000 rows)', iconClass: 'text-orange-500' },
          { icon: 'i-lucide-globe', label: 'Embeddable agent widget', iconClass: 'text-orange-500' },
          { icon: 'i-lucide-bell', label: 'Alert rules and incidents', iconClass: 'text-orange-500' },
          { icon: 'i-lucide-telescope', label: 'Deep Research (standard)', iconClass: 'text-orange-500' },
          { icon: 'i-lucide-book-open', label: `${pro.knowledgeBases} knowledge bases · ${storage(pro.knowledgeStorageMb)}`, iconClass: 'text-orange-500' }
        ]
      },
      {
        title: 'Developer',
        items: [
          { icon: 'i-lucide-code', label: 'REST API with scoped platform keys', iconClass: 'text-emerald-500' },
          { icon: 'i-lucide-terminal', label: 'MCP server for Claude Code, Cursor and VS Code — and A2A for other agents', iconClass: 'text-emerald-500' },
          { icon: 'i-lucide-webhook', label: 'Webhooks & callbacks', iconClass: 'text-emerald-500' }
        ]
      }
    ]
  },
  {
    key: 'business',
    name: 'Business',
    desc: 'More room for teams at production scale',
    priceValue: business.price,
    price: `$${business.price}`,
    period: '/mo',
    icon: 'i-lucide-gem',
    highlight: false,
    credits: formatPlanNumber(business.credits),
    creditsNote: '/month',
    creditsHint: `~${Math.floor(business.credits / 30)} fast or ~${Math.floor(business.credits / 90)} Sonnet runs a day`,
    highlights: [
      'Claude Fable 5.2 and GPT-6.2 Astra, the most capable models',
      'Auto routing sends hard tasks to Opus-class models',
      `${business.concurrentRuns} runs at the same time`,
      'Deep Research at full depth',
      `${business.knowledgeBases} knowledge bases · ${storage(business.knowledgeStorageMb)}`
    ],
    inheritsFrom: 'pro',
    featureGroups: [
      {
        title: 'Models & execution',
        items: [
          { icon: 'i-lucide-crown', label: 'Claude Fable 5.2 and GPT-6.2 Astra — the most capable models (12 credits a run)', iconClass: 'text-violet-500' },
          { icon: 'i-lucide-route', label: 'Auto routing sends complex tasks to Opus-class models (5 credits)', iconClass: 'text-violet-500' },
          { icon: 'i-lucide-infinity', label: `${business.concurrentRuns} concurrent runs`, iconClass: 'text-blue-500' }
        ]
      },
      {
        title: 'Multi-modal',
        items: [
          { icon: 'i-lucide-image', label: `${business.imagesPerRun} images / run · up to ${business.imageSizeMb}MB each`, iconClass: 'text-pink-500' },
          { icon: 'i-lucide-wand-sparkles', label: `${business.generatedImagesPerDay} AI-generated images / day, incl. high quality`, iconClass: 'text-pink-500' }
        ]
      },
      {
        title: 'Scale',
        items: [
          { icon: 'i-lucide-telescope', label: 'Deep Research (deep)', iconClass: 'text-rose-500' },
          { icon: 'i-lucide-book-open', label: `${business.knowledgeBases} knowledge bases · ${storage(business.knowledgeStorageMb)}`, iconClass: 'text-rose-500' }
        ]
      }
    ]
  }
]

/** What a run costs — the model catalog's credit_cost, as of 2026-11-23
 * (migration ml1n2u3p4n5). A long run costs more: see CREDIT_OVERAGE. */
export const CREDIT_COSTS: { credits: number, models: string, plans: string }[] = [
  { credits: 1, models: 'Gemini 3.5 Flash-Lite, Claude Haiku 5.5, GPT-6 Luna', plans: 'All plans' },
  { credits: 3, models: 'Claude Sonnet 5.5, Gemini 4 Hydrogen, GPT-6.1 Terra, GPT-6.2 Sol', plans: 'Pro and Business' },
  { credits: 5, models: 'Claude Opus 5.5, Gemini 4 Carbon', plans: 'Pro and Business' },
  { credits: 12, models: 'Claude Fable 5.2, GPT-6.2 Astra', plans: 'Business' }
]

/** How Run on a list is charged (backend core/run_billing.py, LIST_ROW_CREDITS). */
export const LIST_PRICE = 'Run on a list is cheaper than as many runs: 0.1 credit a row plus 1 credit for every $0.01 of model use — 500 short rows on a fast model come to about 60 credits.'

/** How a long run is charged (backend core/run_billing.py, CREDIT_VALUE_USD). */
export const CREDIT_OVERAGE = 'That’s the least a run costs: a long one is charged 1 credit for every $0.01 of model use, and never more than its cost limit or the credits you have left.'

export const CREDIT_PACKS = LIMITS.creditPacks.map(pack => ({
  credits: formatPlanNumber(pack.credits),
  price: `$${formatPlanNumber(pack.priceCents / 100)}`
}))

// ── Comparison table (billing page and /pricing) ─────────────

export interface CompareRow {
  label: string
  free: string
  pro: string
  business: string
  highlight?: boolean
}

export interface CompareCategory {
  title: string
  rows: CompareRow[]
}

const YES = '✓'
const NO = '—'
const all = (label: string): CompareRow => ({ label, free: YES, pro: YES, business: YES })
const paid = (label: string): CompareRow => ({ label, free: NO, pro: YES, business: YES })
const perTier = (label: string, value: (tier: typeof free) => string): CompareRow =>
  ({ label, free: value(free), pro: value(pro), business: value(business) })

export const COMPARE: CompareCategory[] = [
  {
    title: 'Pricing',
    rows: [
      { label: 'Monthly price', free: 'Free', pro: `$${pro.price}`, business: `$${business.price}`, highlight: true },
      { label: 'Credits', free: `${formatPlanNumber(free.credits)} one-time`, pro: `${formatPlanNumber(pro.credits)} / month`, business: `${formatPlanNumber(business.credits)} / month`, highlight: true },
      { label: 'Approx. fast-model runs / day', free: '— (one-time)', pro: `~${Math.floor(pro.credits / 30)}`, business: `~${Math.floor(business.credits / 30)}` },
      { label: 'Approx. Sonnet runs / day', free: NO, pro: `~${Math.floor(pro.credits / 90)}`, business: `~${Math.floor(business.credits / 90)}` }
    ]
  },
  {
    title: 'AI Models',
    rows: [
      all('Gemini 3.5 Flash-Lite, Claude Haiku 5.5, GPT-6 Luna'),
      paid('Claude Sonnet 5.5, Gemini 4 Hydrogen, GPT-6.1 Terra, GPT-6.2 Sol'),
      paid('Claude Opus 5.5, Gemini 4 Carbon'),
      { label: 'Claude Fable 5.2, GPT-6.2 Astra', free: NO, pro: NO, business: YES },
      { label: 'Auto model routing', free: 'Fast models', pro: 'Up to Sonnet', business: 'Up to Opus' },
      all('BYOK (bring your own API key)')
    ]
  },
  {
    title: 'Execution',
    rows: [
      perTier('Concurrent runs', t => String(t.concurrentRuns)),
      perTier('Run rate limit', t => `${t.runsPerMinute}/min`),
      perTier('Deep Research depth', t => t.researchDepths.join(', '))
    ]
  },
  {
    title: 'Multi-modal (image attachments)',
    rows: [
      perTier('Images per run', t => String(t.imagesPerRun)),
      perTier('Max size per image', t => `${t.imageSizeMb} MB`),
      all('PDF / TXT / CSV / MD attachments')
    ]
  },
  {
    title: 'AI image generation',
    rows: [
      perTier('Generated images / day (platform keys)', t => t.generatedImagesPerDay ? String(t.generatedImagesPerDay) : NO),
      { label: 'Credits per image (low / standard / high)', free: NO, pro: '2 / 3 / —', business: '2 / 3 / 6' },
      { label: 'High-quality images', free: NO, pro: NO, business: YES },
      all('Unlimited with your own OpenAI / Google key')
    ]
  },
  {
    title: 'Core platform',
    rows: [
      all('Chat mode (multi-turn)'),
      all('20+ built-in tools'),
      perTier('Knowledge bases (hybrid search + cited answers)', t => `${t.knowledgeBases} · ${storage(t.knowledgeStorageMb)}`),
      perTier('Documents added / processed again per hour', t => `${t.knowledgeUploadsPerHour} / ${t.knowledgeReprocessingPerHour}`),
      perTier('Knowledge passages processed per day', t => t.knowledgePassagesPerDay.toLocaleString('en-US')),
      all('Learned examples (few-shot from 👍 runs)'),
      all('Schedules (cron)'),
      all('Multi-step agents'),
      all('Approval gating (human-in-loop)'),
      all('Guardrails: personal data, prompt injection, rule of two, allowed destinations'),
      all('Answer moderation and topic limits (a small model checks)'),
      all('Agent teams (sub-agents side by side, shared notes)'),
      all('Agent memory (notes and people)'),
      all('Prompt Library with versions'),
      all('Monitoring & analytics'),
      all('Encrypted secrets vault'),
      all('Debug mode trace'),
      all('Re-run failed runs'),
      all('Gallery of ready-made agents'),
      all('Org roles (Owner/Admin/Member/Viewer)'),
      all('Organization minimum guardrails'),
      all('Audit log')
    ]
  },
  {
    title: 'Power features',
    rows: [
      perTier('Browser agent', t => t.browserAgent ? YES : NO),
      perTier('Evals (golden tests + AI judge)', t => t.evals ? YES : NO),
      paid('Auto-Optimize (prompts improved from failures, tested first)'),
      paid('Custom HTTP tools'),
      paid('MCP server integrations'),
      paid('Run on a list or spreadsheet (up to 2,000 rows)'),
      paid('Embeddable agent widget'),
      paid('Alert rules & incidents')
    ]
  },
  {
    title: 'Developer',
    rows: [
      paid('REST API with scoped keys'),
      paid('MCP server for Claude Code, Cursor and VS Code; A2A'),
      paid('Webhooks & callbacks')
    ]
  }
]
