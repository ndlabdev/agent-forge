// The landing page's words, in one place (docs/LANDING_PLAN.md §2.5, §3).
// Every claim here is something the app does today — check before adding one
// (no testimonials, certifications or numbers it can't back: §11.5).

export interface LandingItem {
  icon: string
  title: string
  text: string
}

/** S3 — what it works with: model providers and the integrations it really has. */
export const WORKS_WITH: { icon: string, label: string }[] = [
  { icon: 'i-simple-icons-anthropic', label: 'Claude' },
  { icon: 'i-simple-icons-openai', label: 'OpenAI' },
  { icon: 'i-simple-icons-googlegemini', label: 'Gemini' },
  { icon: 'i-simple-icons-modelcontextprotocol', label: 'MCP' },
  { icon: 'i-simple-icons-slack', label: 'Slack' },
  { icon: 'i-simple-icons-github', label: 'GitHub' },
  { icon: 'i-simple-icons-googlesheets', label: 'Google Sheets' },
  { icon: 'i-simple-icons-opentelemetry', label: 'OpenTelemetry' }
]

/**
 * What you get (docs/LANDING_V2_PLAN.md §4): the five things a customer gets,
 * the outcome first and then what in the app does it. Every mechanism listed
 * is in the app today; no numbers it can't back.
 */
export const VALUES: { id: string, eyebrow: string, title: string, text: string, how: string, icon: string }[] = [
  {
    id: 'time',
    icon: 'i-lucide-calendar-clock',
    eyebrow: 'Time back',
    title: 'The recurring work runs without you',
    text: 'Replies drafted, leads researched, reports written, the week’s news summed up — on a schedule, from your systems, or 500 tasks at a time.',
    how: 'Tools, your documents and memory · schedules, webhooks, batches, a chat widget, an API'
  },
  {
    id: 'safe',
    icon: 'i-lucide-shield-check',
    eyebrow: 'Fewer mistakes',
    title: 'Nothing risky happens without a yes',
    text: 'The agent stops before the actions you choose — an email, a payment, a deletion — and waits for you, on your laptop or your phone. Personal data can be kept from the model.',
    how: 'Approval steps · guardrails · a step and cost limit on every run'
  },
  {
    id: 'cost',
    icon: 'i-lucide-wallet',
    eyebrow: 'Predictable cost',
    title: 'You know what each run costs',
    text: 'Credits per model, a cost limit per run, an alert when credits run low — or your own model keys, and no credits for those runs.',
    how: 'Per-run limit · usage alerts · spending by agent and person · your own keys'
  },
  {
    id: 'better',
    icon: 'i-lucide-flask-conical',
    eyebrow: 'Better over time',
    title: 'Change a prompt and know it helped',
    text: 'Your own test cases score a change before you save it, and the agent learns from the answers you liked.',
    how: 'Evals · version history · learned examples · Auto-Optimize'
  },
  {
    id: 'calm',
    icon: 'i-lucide-siren',
    eyebrow: 'Calm in production',
    title: 'Hear about a problem before your customers do',
    text: 'An agent that starts failing, stops running, slows down or spends more in a day than you set opens an alert and tells you. Every step is traced.',
    how: 'Alerts and incidents · notifications and push · step traces · analytics'
  }
]

/**
 * Who it's for: the work a team repeats, each with official Gallery templates
 * (utils/gallery-official.json — what each says it does, its tools and what it
 * asks before) and where the agent asks you. Checked against the listings.
 */
export const AUDIENCES: { id: string, label: string, title: string, slugs: string[], asks: string }[] = [
  {
    id: 'support',
    label: 'Support',
    title: 'Answer customers faster, from your own help docs',
    slugs: ['support-reply-drafter', 'support-ticket-triage'],
    asks: 'The drafter writes and you send — or give it email and have every reply wait for your yes.'
  },
  {
    id: 'sales',
    label: 'Sales & marketing',
    title: 'Research before the call, write after it',
    slugs: ['lead-researcher', 'sales-email-writer', 'seo-blog-writer'],
    asks: 'Sales Email Writer asks you before each email it sends.'
  },
  {
    id: 'ops',
    label: 'Research & operations',
    title: 'The weekly digest, the meeting follow-up, the market scan',
    slugs: ['weekly-news-digest', 'meeting-action-tracker', 'competitor-analysis'],
    asks: 'The digest and the meeting tracker ask before anything goes out by email or Slack.'
  },
  {
    id: 'eng',
    label: 'Product & engineering',
    title: 'Review code, size up a dependency, wire up an API',
    slugs: ['code-reviewer', 'github-repo-scout', 'api-integration-builder'],
    asks: 'Calls to GitHub and to an outside API wait for you — and your own code can call any agent over the API or MCP.'
  }
]

/** A run, end to end — the Weekly News Digest template (asks before its email). */
export const RUN_STEPS: (LandingItem & { example: string })[] = [
  {
    icon: 'i-lucide-play',
    title: 'Something starts it',
    text: 'A schedule in your time zone, a webhook from your systems, a chat on your site, the API — or you.',
    example: 'Every Monday, 8:00'
  },
  {
    icon: 'i-lucide-cog',
    title: 'It does the work',
    text: 'It uses its tools, your documents and what it remembers, step by step, within its step and cost limit.',
    example: 'web_search · the week’s news on your topic'
  },
  {
    icon: 'i-lucide-hand',
    title: 'It asks you',
    text: 'Before the actions you chose, it waits — on your laptop or your phone. Rejected, it doesn’t happen.',
    example: '“Email the digest to the team?” · Approve'
  },
  {
    icon: 'i-lucide-send',
    title: 'It delivers',
    text: 'By email, back to your system with a signed callback, in the chat, or as a live document.',
    example: 'email_send · the digest goes out'
  },
  {
    icon: 'i-lucide-activity',
    title: 'You see how it went',
    text: 'Every step traced, with tokens, cost and time. An alert if it starts failing; evals before you change it.',
    example: 'Steps, tokens, cost and time — per run'
  }
]

/** Compared with a chat assistant and with building it yourself — by kind, no product names (Q3). */
export const COMPARE: { row: string, chat: string, diy: string, us: string }[] = [
  { row: 'Works without you', chat: 'Only when you ask, one chat at a time', diy: 'You build the scheduler, the queue and the retries', us: 'Schedules, signed webhooks, batches of 500' },
  { row: 'Asks before risky actions', chat: '—', diy: 'You build saving a run, the approval screen and resuming', us: 'Approve on your phone; the run carries on from there' },
  { row: 'Uses your documents', chat: 'Files you add to a chat or a project', diy: 'You build ingestion and retrieval', us: 'Knowledge bases with citations' },
  { row: 'Proof a change helped', chat: '—', diy: 'You write an eval harness', us: 'Evals on your test cases, version history' },
  { row: 'Hear when it breaks', chat: '—', diy: 'You wire up monitoring and alerts', us: 'Alerts, incidents, step traces, push' },
  { row: 'Team and spending', chat: 'A seat per person', diy: 'You build roles and billing', us: 'Roles, shared credits, spending by person and agent' },
  { row: 'In front of customers', chat: '—', diy: 'You build the widget and the API', us: 'Chat widget, REST API, MCP and A2A' },
  { row: 'Full control of code and hosting', chat: '—', diy: 'Yes — it’s all yours to run', us: 'Hosted for you; your own model keys, traces to your own tools' }
]

/** S7 — deeper looks; each has its own picture (components/landing/visual/*). */
export const DEEP_DIVES: { id: string, eyebrow: string, title: string, points: string[], wide?: boolean }[] = [
  {
    id: 'production',
    wide: true,
    eyebrow: 'Production',
    title: 'Know it’s working — and hear the moment it isn’t',
    points: [
      'Alert rules on any agent: failures in a row, an error rate, no runs for a day, slow runs, or spending above what you set.',
      'An alert opens an incident that says why, reminds you while it lasts, and closes when the agent recovers.',
      'You hear in the app, by email or by push — what needs you comes first. Analytics and every run’s trace show where time and credits go.'
    ]
  },
  {
    id: 'quality',
    eyebrow: 'Quality',
    title: 'Know when it gets better — or worse',
    points: [
      'Evals run your test cases against every version and show what changed; test a change before you save it.',
      'Auto-Optimize learns from thumbs-down answers and failing cases, and tests its prompt before you apply it.',
      'Every run is traced step by step — and can go to Langfuse or any OpenTelemetry backend.'
    ]
  },
  {
    id: 'team',
    eyebrow: 'Teams',
    title: 'One workspace for the whole team',
    points: [
      'Owner, Admin, Member and Viewer roles; share each agent to use, to automate, or to manage.',
      'One pool of credits and its own plan, with spending by person and by agent.',
      'Approvals go to whoever manages the agent; every change is in the activity log.'
    ]
  }
]

/** S9 — security, only what the app does today; no certifications it doesn't hold (§11.5). */
export const SECURITY: LandingItem[] = [
  {
    icon: 'i-lucide-lock',
    title: 'Encrypted keys and secrets',
    text: 'Your model API keys and the secrets your tools use are encrypted with AES-256-GCM and never shown again.'
  },
  {
    icon: 'i-lucide-smartphone',
    title: 'Two-factor sign-in',
    text: 'Authenticator-app codes at sign-in. See every device you’re signed in on, and sign any of them out.'
  },
  {
    icon: 'i-lucide-scan-eye',
    title: 'Guardrails against prompt injection',
    text: 'Web pages and e-mails reach the model marked as data; instructions hidden in them are flagged, and a small model can take a second look. With the rule of two, an action after outside content waits for you. Personal data can be hidden from the model, masked or blocked.'
  },
  {
    icon: 'i-lucide-shield-alert',
    title: 'Approval before risky actions',
    text: 'The tools you choose wait for a yes; the browser agent asks before clicks that pay, delete, send or submit.'
  },
  {
    icon: 'i-lucide-users',
    title: 'Roles and sharing levels',
    text: 'Owner, Admin, Member and Viewer, and per-agent access: use, automate or manage.'
  },
  {
    icon: 'i-lucide-scroll-text',
    title: 'Audit log',
    text: 'Sign-ins and failed ones, password and two-factor changes, devices signed out, keys, secrets and tools allowed to run without asking; team changes go to the organization’s activity feed.'
  },
  {
    icon: 'i-lucide-network',
    title: 'No reach into private networks',
    text: 'Tools that fetch from the web refuse internal and private addresses; the browser goes out through a proxy.'
  },
  {
    icon: 'i-lucide-wallet',
    title: 'Limits on every run',
    text: 'A step limit and a credit budget per run, and alerts when credits run low or a monthly budget is reached.'
  }
]

/** S12 — questions people ask before signing up; also the FAQPage JSON-LD. */
export const FAQ: { q: string, a: string }[] = [
  {
    q: 'What is a credit?',
    a: 'Credits pay for the model a run uses: 1 credit on a fast model (Gemini 3.5 Flash-Lite, Claude Haiku 4.5, GPT-5.4 Nano), 3 on Claude Sonnet 5.5, Gemini 3.8 Flash or GPT-5.4 Mini, and 5 on Claude Opus 5.5 or GPT-5.1. Generated images and deeper research cost more. If a run fails or times out, its credits come back.'
  },
  {
    q: 'Can I use my own API keys?',
    a: 'Yes. Add an Anthropic, OpenAI or Google key, and runs on that provider use your key and no model credits. Keys are stored encrypted. The models you can pick still follow your plan.'
  },
  {
    q: 'Is there a free plan?',
    a: 'Yes. You start with 150 credits, once, and no card. The Free plan has approvals, knowledge bases, schedules, multi-step agents and teams; Pro adds every model, evals, the browser agent, custom tools, MCP servers, the chat widget and the API.'
  },
  {
    q: 'Do you train AI models on my data?',
    a: 'No. Heedpilot doesn’t use your prompts, documents or results to train AI models. To run your agent, they go to the model provider you use.'
  },
  {
    q: 'Can I cancel at any time?',
    a: 'Yes, from Settings › Plan & credits: Change plan opens Stripe’s customer portal. The plan stays until the period ends, then you move to Free and keep the credits you have. Monthly credits you don’t use carry over.'
  },
  {
    q: 'How does it work for a team?',
    a: 'Create an organization, invite people as Owner, Admin, Member or Viewer, and share agents with them. The organization has its own plan and one pool of credits, with spending shown by person and by agent.'
  },
  {
    q: 'Do I need to write code?',
    a: 'No. Start from a template or describe the agent, then pick its tools, its documents and the actions that need your approval. Developers can also call agents over the REST API, start them from webhooks, or use them from Claude Code, Cursor or VS Code over MCP.'
  },
  {
    q: 'What if an agent breaks at night?',
    a: 'Put alert rules on it — failures in a row, an error rate, no runs for a day, slow runs or daily spending. When one fires, an incident opens and tells you in the app, by email or by push, and reminds you until the agent recovers (Pro and Business).'
  },
  {
    q: 'What is MCP?',
    a: 'The Model Context Protocol is an open standard for connecting AI apps to tools. Your agents can use tools from MCP servers, and Heedpilot is an MCP server itself, so Claude Code, Cursor or VS Code can run your agents (Pro and Business).'
  },
  {
    q: 'What happens when an agent wants to do something risky?',
    a: 'You choose which tools need approval. The run pauses, you get a notification, and you approve or reject — on your laptop or your phone. Nothing is sent until you do. With the rule of two on (the default for new agents), any action after the agent read a web page, an e-mail or a visitor’s message — while it can reach your private data — waits for you too, and e-mail and HTTP requests can be limited to the addresses and sites you list.'
  }
]

/** schema.org FAQPage for a list of questions (rich results). */
export function faqJsonLd(items: { q: string, a: string }[]) {
  return {
    '@context': 'https://schema.org',
    '@type': 'FAQPage',
    'mainEntity': items.map(item => ({
      '@type': 'Question',
      'name': item.q,
      'acceptedAnswer': { '@type': 'Answer', 'text': item.a }
    }))
  }
}
