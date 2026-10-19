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

/** S4 — what goes wrong without it, and what changes. */
export const PROBLEMS: { problem: string, answer: string, icon: string }[] = [
  {
    icon: 'i-lucide-shield-check',
    problem: 'An agent sends the wrong email, or spends money, while nobody is watching.',
    answer: 'Risky steps wait for a person — approve from your phone. Guardrails keep personal data away from the model, and every run has a budget.'
  },
  {
    icon: 'i-lucide-chart-line',
    problem: 'You change a prompt and can’t tell if the agent got better or worse.',
    answer: 'Evals score every version on your own test cases, and Auto-Optimize proposes a better prompt — tested before you apply it.'
  },
  {
    icon: 'i-lucide-users',
    problem: 'Everyone keeps their own copy of the agent, and nobody knows what it costs.',
    answer: 'Share agents across your team with roles and levels, use one pool of credits, and see spending by person and by agent.'
  }
]

/** S5 — what an agent can do and where it runs. `wide`: a bigger tile on desktop. */
export const FEATURES: (LandingItem & { wide?: boolean })[] = [
  {
    icon: 'i-lucide-wrench',
    title: 'Tools that act',
    text: 'Search and read the web, call APIs, send email and Slack messages, work with GitHub, Google Sheets and PDFs, run code — or add your own HTTP tools and MCP servers.',
    wide: true
  },
  {
    icon: 'i-lucide-shield-alert',
    title: 'Human approval',
    text: 'Pick the actions that need a yes. The run pauses, you get a notification, and you decide — on your laptop or your phone.'
  },
  {
    icon: 'i-lucide-book-open',
    title: 'Knowledge bases',
    text: 'Answers grounded in your PDFs, docs and pages, with citations to the passages they came from.'
  },
  {
    icon: 'i-lucide-list-checks',
    title: 'Multi-step agents',
    text: 'Chain agents in order or in parallel, run a step only when a condition holds, and put an approval step where a person should decide.',
    wide: true
  },
  {
    icon: 'i-lucide-brain',
    title: 'Memory',
    text: 'Notes the agent always knows, and what it learns about each person it talks to — which they can see and delete.'
  },
  {
    icon: 'i-lucide-telescope',
    title: 'Deep Research',
    text: 'Plans the question, reads many sources and writes a report with citations — on its own or as a step.'
  },
  {
    icon: 'i-lucide-mouse-pointer-click',
    title: 'Browser agent',
    text: 'Clicks, types and reads in a real browser, and asks before anything it can’t take back.'
  },
  {
    icon: 'i-lucide-clipboard-check',
    title: 'Evals & Auto-Optimize',
    text: 'Golden test cases scored by assertions and an AI judge, compared across versions.'
  },
  {
    icon: 'i-lucide-rocket',
    title: 'Run it anywhere',
    text: 'On a schedule, from a webhook, in batches, as a chat widget on your site, through the REST API, or from Claude Code and Cursor over MCP.',
    wide: true
  }
]

/** S6 — how it works, in three steps. */
export const STEPS: LandingItem[] = [
  {
    icon: 'i-lucide-hammer',
    title: 'Build',
    text: 'Start from a template or a prompt. Pick its tools and its model — Claude, GPT or Gemini, or the router chooses.'
  },
  {
    icon: 'i-lucide-plug',
    title: 'Connect',
    text: 'Give it your documents, your API keys (kept encrypted) and the actions that need your approval.'
  },
  {
    icon: 'i-lucide-play',
    title: 'Run & watch',
    text: 'Run it by hand, on a schedule or from your systems. Every step is traced; risky ones wait for you.'
  }
]

/** S7 — deeper looks; each has its own picture (components/landing/visual/*). */
export const DEEP_DIVES: { id: string, eyebrow: string, title: string, points: string[] }[] = [
  {
    id: 'trust',
    eyebrow: 'Trust',
    title: 'Let it act — on your terms',
    points: [
      'Approval for the tools and steps you choose; risky browser actions always ask.',
      'Guardrails find personal data — emails, phone and card numbers, IDs, secrets — and hide it from the model, mask it or block it; prompt injections are flagged.',
      'API keys and secrets stay encrypted (AES-256-GCM); each run has a step and cost limit.'
    ]
  },
  {
    id: 'quality',
    eyebrow: 'Quality',
    title: 'Know when it gets better — or worse',
    points: [
      'Evals run your test cases against every version and show what changed.',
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
      'One pool of credits, with spending by person and by agent.',
      'Approvals go to whoever manages the agent; every change is in the activity log.'
    ]
  },
  {
    id: 'ship',
    eyebrow: 'Ship',
    title: 'Put it where the work is',
    points: [
      'A chat widget for your website — one script tag.',
      'Webhooks to start runs from your systems, with signed callbacks for the results.',
      'Scoped API keys, and an MCP server for Claude Code, Cursor and VS Code.'
    ]
  }
]

/** S8 — templates from the catalog (agent_templates, as of 2026-10-19), picked for the page. */
export const USE_CASES: (LandingItem & { tools: string[] })[] = [
  {
    icon: 'i-lucide-book-open',
    title: 'Deep Research Agent',
    text: 'Researches any topic across many sources, checks claims and writes a cited report with key takeaways.',
    tools: ['web_search', 'web_scrape', 'file_create']
  },
  {
    icon: 'i-lucide-binoculars',
    title: 'Competitor Analyst',
    text: 'Looks at competitors’ pricing, features and positioning, and writes a comparison with recommendations.',
    tools: ['web_search', 'web_scrape', 'file_create']
  },
  {
    icon: 'i-lucide-clipboard-check',
    title: 'Meeting Action Tracker',
    text: 'Turns meeting notes into action items, decisions and follow-ups — and tells the team on Slack and by email.',
    tools: ['slack_notify', 'email_send', 'file_create']
  },
  {
    icon: 'i-lucide-file-scan',
    title: 'PDF Report Analyzer',
    text: 'Reads research papers, financial or legal PDFs, pulls out the tables and summarizes the findings.',
    tools: ['pdf_read', 'web_search', 'file_create']
  },
  {
    icon: 'i-lucide-github',
    title: 'GitHub Repo Scout',
    text: 'Sizes up a repository — structure, open issues, pull-request activity, docs — before you adopt it.',
    tools: ['github', 'web_search']
  },
  {
    icon: 'i-lucide-mail',
    title: 'Email Composer',
    text: 'Drafts outreach, follow-ups and newsletters in the right tone, and can send them — after your approval, if you ask for it.',
    tools: ['email_send', 'web_search']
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
    text: 'Authenticator-app codes at sign-in, and one click to sign out of every device.'
  },
  {
    icon: 'i-lucide-scan-eye',
    title: 'Personal data guardrails',
    text: 'Emails, phone and card numbers, IDs and secrets are found, then hidden from the model, masked or blocked.'
  },
  {
    icon: 'i-lucide-shield-alert',
    title: 'Approval before risky actions',
    text: 'The tools you choose wait for a yes; the browser agent always asks before anything it can’t take back.'
  },
  {
    icon: 'i-lucide-users',
    title: 'Roles and sharing levels',
    text: 'Owner, Admin, Member and Viewer, and per-agent access: use, automate or manage.'
  },
  {
    icon: 'i-lucide-scroll-text',
    title: 'Audit log',
    text: 'Sign-ins, failed sign-ins, password and API-key changes are logged; team changes go to the organization’s activity feed.'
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
    a: 'Yes. You start with 150 credits, once, and no card. The Free plan has approvals, knowledge bases, schedules, multi-step agents, evals and teams; Pro adds every model, custom tools, MCP servers, the chat widget and the API.'
  },
  {
    q: 'Do you train AI models on my data?',
    a: 'No. Heedpilot doesn’t use your prompts, documents or results to train AI models. To run your agent, they go to the model provider you use.'
  },
  {
    q: 'Can I cancel at any time?',
    a: 'Yes, from Billing, through Stripe’s customer portal. When the subscription ends you move to the Free plan and keep the credits you have. Monthly credits you don’t use carry over.'
  },
  {
    q: 'How does it work for a team?',
    a: 'Create an organization, invite people as Owner, Admin, Member or Viewer, and share agents with them. The organization has its own plan and one pool of credits, with spending shown by person and by agent.'
  },
  {
    q: 'What is MCP?',
    a: 'The Model Context Protocol is an open standard for connecting AI apps to tools. Your agents can use tools from MCP servers, and Heedpilot is an MCP server itself, so Claude Code, Cursor or VS Code can run your agents (Pro and Business).'
  },
  {
    q: 'What happens when an agent wants to do something risky?',
    a: 'You choose which tools need approval. The run pauses, you get a notification, and you approve or reject — on your laptop or your phone. Nothing is sent until you do.'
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
