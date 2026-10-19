<script setup lang="ts">
import { BRAND } from '~/utils/brand'

// The Privacy Policy — a draft written from what the app does (docs/LANDING_PLAN.md
// §11.6). Every statement about data here must stay true of the code: check
// retention (workers/tasks.py, core/memory.py), the services data goes to
// (config.py) and the cookies before changing it.
definePageMeta({ layout: 'marketing' })
</script>

<template>
  <LegalPage
    title="Privacy Policy"
    :description="`How ${BRAND} collects, uses and protects personal data, who it is shared with, and the choices you have.`"
    path="/privacy"
  >
    <p>
      This policy explains what personal data {{ BRAND }} (“we”, “us”) collects when you use our website and service,
      why, who we share it with, how long we keep it, and the rights you have. {{ BRAND }} is operated by
      <LegalFact field="entity" />, <LegalFact field="address" />, <LegalFact field="country" />, which is the controller
      of your personal data. Questions or requests: <LegalFact field="email" />.
    </p>

    <h2 id="what-we-collect">
      1. What we collect
    </h2>
    <ul>
      <li><strong>Account data:</strong> your email address, name and password (stored only as a hash). If you sign in with Google or GitHub, we receive your name, email address and profile picture from them.</li>
      <li><strong>Security data:</strong> your two-factor authentication secret (if you turn it on), sign-in events, and the IP address and browser of security events such as sign-ins and password changes.</li>
      <li><strong>Content you give the service:</strong> agent instructions, tasks, chat messages, files you upload, documents in knowledge bases, and the results agents produce. This can include personal data about you or others; you decide what to put in.</li>
      <li><strong>Agent memory:</strong> if you turn memory on for an agent, it keeps notes and facts it learns about the people it talks to.</li>
      <li><strong>Keys and secrets:</strong> model API keys and secrets you store for your tools. They are encrypted (AES-256-GCM) and never shown again.</li>
      <li><strong>Billing data:</strong> your plan, credit balance and payment history. Card details are handled by Stripe; we never see or store your card number.</li>
      <li><strong>Usage and technical data:</strong> runs, steps, credits and costs, error reports, and the IP address of requests (used for rate limiting and security).</li>
      <li><strong>Chat widget visitors:</strong> if you put an agent’s chat widget on your website, we keep an anonymous visitor ID and the conversation, on your behalf.</li>
      <li><strong>Analytics:</strong> only if you agree to analytics cookies — see <a href="#cookies">Cookies</a>.</li>
    </ul>

    <h2 id="how-we-use-it">
      2. How we use it, and on what basis
    </h2>
    <ul>
      <li><strong>To provide the service</strong> — run your agents, store your content, send the emails and notifications you ask for (performance of our contract with you).</li>
      <li><strong>To keep it secure</strong> — detect abuse, enforce limits, investigate incidents (our legitimate interest in a safe service).</li>
      <li><strong>To bill you</strong> — process payments and keep records the law requires (contract and legal obligation).</li>
      <li><strong>To improve the website</strong> — understand which pages help visitors, with analytics you have agreed to (consent, which you can withdraw at any time).</li>
    </ul>
    <p>
      <strong>We do not sell your personal data, and we do not use your content to train AI models.</strong>
    </p>

    <h2 id="who-we-share-it-with">
      3. Who we share it with
    </h2>
    <p>We share personal data only with the service providers we need to run {{ BRAND }}, and only what each one needs:</p>
    <ul>
      <li><strong>AI model providers</strong> — Anthropic, OpenAI and Google receive the prompts, documents and tool results of a run to produce the agent’s answer, and Google or OpenAI create search indexes (embeddings) of knowledge-base documents. If you use your own API key, your agreement with that provider applies.</li>
      <li><strong>Web search providers</strong> (Tavily, Brave) receive the search queries your agents make.</li>
      <li><strong>Stripe</strong> processes payments.</li>
      <li><strong>Resend</strong> sends emails: account emails, and emails your agents send.</li>
      <li><strong>Hosting, storage and error monitoring</strong> providers that run our servers, store files and report errors.</li>
      <li><strong>Google Analytics</strong>, only with your consent.</li>
      <li><strong>Destinations you choose</strong> — tools, webhooks, MCP servers or observability services (such as Langfuse) that you connect receive what you send them.</li>
    </ul>
    <p>
      We may also disclose data when the law requires it, or to protect the rights and safety of our users and the public.
      If {{ BRAND }} is sold or merged, data would pass to the new owner under this policy.
    </p>

    <h2 id="international-transfers">
      4. International transfers
    </h2>
    <p>
      Our providers may process data in countries other than yours, including the United States. Where the law requires it,
      we rely on safeguards such as the European Commission’s standard contractual clauses, and on the transfer
      requirements of Vietnam’s Personal Data Protection Law.
    </p>

    <h2 id="how-long-we-keep-it">
      5. How long we keep it
    </h2>
    <ul>
      <li>Account data, agents, runs, chats and knowledge bases: until you delete them or your account.</li>
      <li>Security (audit) log entries: 180 days.</li>
      <li>Agent memory: facts about a person expire 180 days after they were last used; saved past runs after 30 days; notes you write stay until you delete them. People can ask an agent’s owner to forget them.</li>
      <li>Chat widget visitors: removed after 90 days without activity.</li>
      <li>Billing records: as long as tax and accounting law requires.</li>
    </ul>
    <p>
      You can delete your account in Settings at any time; your runs, agents, files and other content are deleted with it.
      Organizations you own must be transferred or deleted first.
    </p>

    <h2 id="your-rights">
      6. Your rights
    </h2>
    <p>
      Depending on where you live (for example under the GDPR or Vietnam’s Personal Data Protection Law), you can ask to
      access, correct, delete or receive a copy of your personal data, object to or restrict how we use it, and withdraw
      consent at any time. Much of this you can do yourself in the app; for anything else, write to
      <LegalFact field="email" />. We answer within the time the law sets, and you can also complain to your data
      protection authority.
    </p>
    <p>
      If you use {{ BRAND }} to process other people’s data — for example customers who talk to your agent — you are
      responsible for that processing, and we process it on your behalf.
    </p>

    <h2 id="cookies">
      7. Cookies and similar storage
    </h2>
    <ul>
      <li><strong>Necessary:</strong> a sign-in cookie that keeps you signed in, a small cookie that tells the website you are signed in (so it can open your dashboard), and your choice of light or dark mode, stored in your browser.</li>
      <li><strong>Analytics (optional):</strong> Google Analytics cookies, set only after you accept them in the cookie banner. You can change your choice at any time with “Cookie settings” at the bottom of our website’s pages.</li>
    </ul>

    <h2 id="security">
      8. Security
    </h2>
    <p>
      We protect data with encryption in transit and for keys and secrets at rest, access controls, two-factor
      authentication, and logging of security events. No system is perfectly secure; if a breach affects your data, we
      will tell you and the authorities as the law requires.
    </p>

    <h2 id="children">
      9. Children
    </h2>
    <p>
      {{ BRAND }} is not meant for anyone under 16, and we do not knowingly collect their data. If you believe a child has
      given us personal data, contact us and we will delete it.
    </p>

    <h2 id="changes">
      10. Changes to this policy
    </h2>
    <p>
      We will post any change here with a new effective date, and tell you by email or in the app before a significant
      change takes effect.
    </p>

    <h2 id="contact">
      11. Contact
    </h2>
    <p>
      <LegalFact field="entity" />, <LegalFact field="address" />, <LegalFact field="country" /> —
      <LegalFact field="email" />.
    </p>
  </LegalPage>
</template>
