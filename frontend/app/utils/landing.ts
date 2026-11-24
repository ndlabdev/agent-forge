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

/** How a cell in the comparison reads: included, you'd build it, or not there. */
export type CompareMark = 'yes' | 'build' | 'no'
export interface CompareCell { mark: CompareMark, text?: string }

/**
 * Why Heedpilot (v3, C1): compared with a chat assistant and with building it
 * yourself — by kind, no product names (Q3) — each cell led by a mark, and
 * honest about the last row, where building it yourself wins.
 */
export const COMPARE: { row: string, chat: CompareCell, diy: CompareCell, us: CompareCell }[] = [
  { row: 'Runs without you', chat: { mark: 'no', text: 'Only when you ask' }, diy: { mark: 'build', text: 'A scheduler, a queue, retries' }, us: { mark: 'yes', text: 'Schedules, webhooks, lists of 2,000 rows' } },
  { row: 'Waits for your yes', chat: { mark: 'no' }, diy: { mark: 'build', text: 'Pause, an approval screen, resume' }, us: { mark: 'yes', text: 'Approve on your phone; the run carries on' } },
  { row: 'Answers from your documents', chat: { mark: 'yes', text: 'Files added to a chat or project' }, diy: { mark: 'build', text: 'Ingestion and retrieval' }, us: { mark: 'yes', text: 'Knowledge bases with citations' } },
  { row: 'Test before you change it', chat: { mark: 'no' }, diy: { mark: 'build', text: 'An eval harness' }, us: { mark: 'yes', text: 'Evals on your cases, version history' } },
  { row: 'Tells you when it breaks', chat: { mark: 'no' }, diy: { mark: 'build', text: 'Monitoring and alerts' }, us: { mark: 'yes', text: 'Incidents, step traces, push' } },
  { row: 'Team and spending', chat: { mark: 'yes', text: 'A seat per person' }, diy: { mark: 'build', text: 'Roles and billing' }, us: { mark: 'yes', text: 'Shared credits, spending by person and agent' } },
  { row: 'In front of customers', chat: { mark: 'no' }, diy: { mark: 'build', text: 'A widget and an API' }, us: { mark: 'yes', text: 'Chat widget, REST API, MCP and A2A' } },
  { row: 'Code and servers are yours', chat: { mark: 'no' }, diy: { mark: 'yes', text: 'All yours to run' }, us: { mark: 'no', text: 'Hosted for you — your own model keys if you like, traces sent to your own tools' } }
]

/** The product tour (v3): one real screen per part, light and dark
 * (public/landing/tour/<id>-<theme>.webp, taken from the app at 2x). */
export const TOUR: { id: string, title: string, text: string, where: string, alt: string, icon: string, w: number, h: number, center?: boolean }[] = [
  {
    id: 'teams', title: 'Agent teams', icon: 'i-lucide-network', w: 1800, h: 1530,
    where: 'Run · SEA market coordinator',
    text: 'A coordinator splits the task; three analysts run side by side, each leaves a note, and their answers come back in the order asked.',
    alt: 'A run drawn as a diagram: the coordinator, three sub-agents that ran side by side with the notes they left, and the answer.'
  },
  {
    id: 'approval', title: 'Approvals', icon: 'i-lucide-shield-check', w: 1800, h: 898, center: true,
    where: 'Run · Refund Assistant',
    text: 'Before an email, a payment or a delete, the run stops and shows exactly what it wants to do — approve it from your laptop or your phone.',
    alt: 'An email to a customer about a refund, waiting with Approve and Reject buttons.'
  },
  {
    id: 'evals', title: 'Evals', icon: 'i-lucide-clipboard-check', w: 1468, h: 2168,
    where: 'Agent · Evals',
    text: 'Your test cases run on every version. Each check says what it expected and what it found, beside the answer.',
    alt: 'An eval result: 2 of 3 right, one didn’t finish, and a case with its checks in words next to the answer.'
  },
  {
    id: 'quality', title: 'Quality', icon: 'i-lucide-chart-column', w: 1800, h: 1585,
    where: 'Agent · Overview',
    text: 'Runs, failures and ratings month by month, with each saved version marked — and the answers people rated down.',
    alt: 'The Quality block: tests, finished runs, ratings, runs by month and answers rated down.'
  },
  {
    id: 'guardrails', title: 'Guardrails', icon: 'i-lucide-shield-alert', w: 1800, h: 816, center: true,
    where: 'Agent · Configuration',
    text: 'The rule of two: once it has read a web page or an e-mail, an action that could leak your data waits for you. E-mail and HTTP go only where you allow.',
    alt: 'Guardrails › Actions: what the agent can do, the rule of two switch, and the allowed e-mail and HTTP destinations.'
  },
  {
    id: 'alerts', title: 'Alerts', icon: 'i-lucide-bell-ring', w: 1800, h: 405, center: true,
    where: 'Alerts',
    text: 'An agent that stops running or keeps failing opens an incident that says why — in the app, by e-mail or push — until it recovers.',
    alt: 'An open incident: Support Reply Drafter has had no runs in the last day.'
  }
]

/**
 * Security (v3, S2): an attack stopped step by step, then the rest one line
 * each — only what the app does today; no certifications it doesn't hold (§11.5).
 * Approvals and run limits are left to the sections above.
 */
export const SECURITY_ATTACK: { title: string, text: string }[] = [
  { title: 'Read as data, not orders.', text: 'The page reaches the model marked as outside content.' },
  { title: 'The hidden instruction is flagged.', text: 'A small model can take a second look.' },
  { title: 'The e-mail doesn’t go.', text: 'That address isn’t on your list — and after the web, sending waits for your yes.' }
]

export const SECURITY: LandingItem[] = [
  { icon: 'i-lucide-lock', title: 'Encrypted keys', text: 'Model keys and tool secrets are stored encrypted and never shown again.' },
  { icon: 'i-lucide-eye-off', title: 'Personal data kept out', text: 'Hidden from the model, masked in answers, or blocked.' },
  { icon: 'i-lucide-smartphone', title: 'Two-factor sign-in', text: 'See every device you’re signed in on; sign any of them out.' },
  { icon: 'i-lucide-users', title: 'Roles and access', text: 'Owner, Admin, Member, Viewer — and access per agent.' },
  { icon: 'i-lucide-scroll-text', title: 'Audit log', text: 'Sign-ins, key and secret changes, tools allowed to run without asking.' },
  { icon: 'i-lucide-globe-lock', title: 'No private networks', text: 'Web tools refuse internal addresses; the browser goes out through a proxy.' }
]

/** S12 — questions people ask before signing up; also the FAQPage JSON-LD. */
export const FAQ: { q: string, a: string }[] = [
  {
    q: 'What is a credit?',
    a: 'Credits pay for the model a run uses: at least 1 credit on a fast model (Gemini 3.5 Flash-Lite, Claude Haiku 5.5, GPT-6 Luna), 3 on Claude Sonnet 5.5, Gemini 4 Hydrogen, GPT-6.1 Terra or GPT-6.2 Sol, 5 on Claude Opus 5.5 or Gemini 4 Carbon, and 12 on Claude Fable 5.2 or GPT-6.2 Astra (Business). A long run costs 1 credit for every $0.01 of model use, never more than its cost limit or the credits you have left. A list costs less: 0.1 credit a row plus its model use. Generated images and deeper research cost more. If a run fails or times out, its credits come back; one stopped at its cost limit is charged for the work it did.'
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
