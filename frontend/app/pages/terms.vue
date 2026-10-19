<script setup lang="ts">
import { BRAND } from '~/utils/brand'
import { PLAN_LIMITS } from '~/utils/plans'

// The Terms of Service — a draft written from how the app works
// (docs/LANDING_PLAN.md §11.6). The billing terms must match billing.py:
// monthly credits added on each paid invoice, kept on cancel, bought credits
// with no expiry, credits returned when a run fails or times out.
definePageMeta({ layout: 'marketing' })
</script>

<template>
  <LegalPage
    title="Terms of Service"
    :description="`The terms for using ${BRAND}: accounts, acceptable use, plans and credits, AI output, your content, and liability.`"
    path="/terms"
  >
    <p>
      These terms are an agreement between you and <LegalFact field="entity" /> (“we”, “us”), which operates {{ BRAND }}.
      By creating an account or using the service you accept them. If you use {{ BRAND }} for an organization, you accept
      them for that organization and confirm you may do so. Our <NuxtLink to="/privacy">Privacy Policy</NuxtLink> explains
      how we handle personal data.
    </p>

    <h2 id="accounts">
      1. Your account
    </h2>
    <ul>
      <li>You must be at least 16, and old enough to make a contract where you live.</li>
      <li>Give accurate information and keep your password, API keys and two-factor codes safe. You are responsible for what happens under your account and your API keys.</li>
      <li>Tell us at <LegalFact field="email" /> if you think your account has been misused.</li>
    </ul>

    <h2 id="acceptable-use">
      2. Acceptable use
    </h2>
    <p>You may not use {{ BRAND }}, or let your agents be used, to:</p>
    <ul>
      <li>break the law or the rights of others, including privacy and intellectual property;</li>
      <li>send spam, or messages people have not agreed to receive;</li>
      <li>attack, probe or overload any system, or get around security or rate limits — ours or anyone else’s;</li>
      <li>collect data from websites against their terms or the law, or with the browser agent sign in where you are not allowed to;</li>
      <li>create malware, deceive people about who they are talking to, or produce content that is illegal or harms children;</li>
      <li>break the usage policies of the AI model providers (Anthropic, OpenAI, Google);</li>
      <li>resell or share access to the service, except through the features made for it (organizations, the chat widget, the API).</li>
    </ul>
    <p>We may stop a run, remove content or suspend an account that breaks these rules.</p>

    <h2 id="plans-and-credits">
      3. Plans, credits and payment
    </h2>
    <ul>
      <li><strong>Credits.</strong> Runs use credits, by the model and tools they use; current costs are on the <NuxtLink to="/pricing">pricing page</NuxtLink>. When a run fails or times out, its credits are returned automatically.</li>
      <li><strong>Free plan.</strong> New accounts get {{ PLAN_LIMITS.free.credits }} credits once. We may change or end the Free plan with notice.</li>
      <li><strong>Subscriptions.</strong> Pro and Business are billed monthly in advance through Stripe and renew automatically until cancelled. Each paid month adds that plan’s credits to your balance; unused credits carry over.</li>
      <li><strong>Cancelling.</strong> You can cancel at any time in Billing. When the subscription ends you move to the Free plan and keep your remaining credits.</li>
      <li><strong>Credit packs.</strong> Credits you buy separately do not expire while your account exists.</li>
      <li><strong>Refunds.</strong> <LegalFact field="refunds" /> This does not limit any right to a refund that the law gives you.</li>
      <li><strong>Prices.</strong> Prices are in US dollars and exclude taxes unless shown otherwise. We will tell you at least 30 days before a price change applies to your subscription.</li>
      <li><strong>Organizations.</strong> An organization’s plan and credits belong to the organization. Its owner manages billing, and its credits end if the organization is deleted.</li>
      <li><strong>Your own API keys.</strong> Runs on your own model API key don’t use model credits; you pay that provider under your agreement with them.</li>
    </ul>

    <h2 id="ai-output">
      4. AI output and agent actions
    </h2>
    <ul>
      <li>AI models can be wrong, incomplete or inconsistent. Check output before you rely on it, especially for legal, medical, financial or safety decisions.</li>
      <li>Agents act with the tools and permissions you give them. You are responsible for the actions your agents take — including actions you approve — and for setting approvals, limits and guardrails that fit your use.</li>
      <li>Approvals, guardrails and limits reduce risk; they do not remove it.</li>
    </ul>

    <h2 id="your-content">
      5. Your content
    </h2>
    <ul>
      <li>You own what you put in and what your agents produce for you. You give us the permission we need to host, process and transmit it to run the service for you, including sending it to the providers in our Privacy Policy. We do not use it to train AI models.</li>
      <li>You confirm you have the rights and any consents needed for the content and personal data you put in.</li>
      <li>If you publish an agent to the marketplace, other users can see and copy its setup (instructions, tools and settings). Don’t publish secrets or anything you don’t want shared.</li>
    </ul>

    <h2 id="api">
      6. API, integrations and limits
    </h2>
    <p>
      Use of the API, webhooks, the chat widget and the MCP server is subject to these terms and to the rate and plan limits
      shown in the app. Third-party services you connect are governed by their own terms; we are not responsible for them.
    </p>

    <h2 id="our-service">
      7. Our service
    </h2>
    <p>
      {{ BRAND }}, its software and brand belong to us. We keep improving the service and may change or remove features;
      if a change takes away a significant paid feature, we will tell you beforehand. We aim for the service to be
      available at all times but do not promise it will be uninterrupted.
    </p>

    <h2 id="suspension">
      8. Suspension and ending
    </h2>
    <p>
      You can stop using {{ BRAND }} and delete your account at any time. We may suspend or end your access if you break
      these terms, if the law requires it, or to protect the service or others — with notice where reasonable. After your
      account is deleted, your content is deleted as described in the Privacy Policy.
    </p>

    <h2 id="disclaimers">
      9. Disclaimers and liability
    </h2>
    <p>
      The service is provided “as is” and “as available”, without warranties of any kind, to the extent the law allows.
      To the extent the law allows, we are not liable for indirect or consequential losses, lost profits or lost data, and
      our total liability for any claim is limited to the amount you paid us in the 12 months before it. Nothing in these
      terms limits liability that cannot be limited by law, or the rights consumers have under the law where they live.
    </p>
    <p>
      You agree to cover our reasonable losses from claims caused by your content, your agents’ actions or your breach of
      these terms.
    </p>

    <h2 id="law">
      10. Governing law
    </h2>
    <p>
      These terms are governed by <LegalFact field="governingLaw" />. We will first try to resolve any dispute informally;
      write to <LegalFact field="email" />.
    </p>

    <h2 id="changes">
      11. Changes to these terms
    </h2>
    <p>
      We will post changes here with a new effective date and tell you by email or in the app at least 30 days before a
      significant change takes effect. If you keep using {{ BRAND }} after that, the new terms apply; if you don’t agree,
      you can delete your account.
    </p>

    <h2 id="contact">
      12. Contact
    </h2>
    <p>
      <LegalFact field="entity" />, <LegalFact field="address" />, <LegalFact field="country" /> —
      <LegalFact field="email" />.
    </p>
  </LegalPage>
</template>
