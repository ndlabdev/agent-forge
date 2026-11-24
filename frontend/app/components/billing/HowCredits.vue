<script setup lang="ts">
/** How credits work: what a run costs, and the answers people ask for — true
 * of the code today (docs/BILLING_PLAN.md E11, Q5, Q6). */
const open = defineModel<boolean>('open', { default: false })

const FAQ = [
  {
    label: 'Do credits expire?',
    content: 'No. Credits you buy and the credits a plan adds each month go to your balance and stay there until they are spent.'
  },
  {
    label: 'Do a plan\'s monthly credits roll over?',
    content: 'Yes. Each renewal adds the plan\'s credits to your balance; nothing is taken away at the end of the month.'
  },
  {
    label: 'What happens when I run out?',
    content: 'Runs that need credits don\'t start, and a batch stops where it is. Buy a pack, or wait for the plan\'s next credits. Runs of a model whose provider has your own key (Settings › Model provider keys) spend no credits.'
  },
  {
    label: 'Can I change my plan?',
    content: 'Yes, from Change plan. Stripe works out the difference for the rest of the period, and the new plan\'s credits come with each renewal. Cancelling keeps the plan until the period ends.'
  },
  {
    label: 'Where are my receipts?',
    content: 'In Manage billing: your invoices and receipts, and the card Stripe charges.'
  },
  {
    label: 'Why did a run cost more than its model\'s credits?',
    content: 'A long run is charged for its model use: 1 credit for every $0.01, past its model\'s credits. It never spends more than the agent\'s cost limit or the credits you have left; Credit activity shows the extra as "Run went past its … credits".'
  },
  {
    label: 'What does Run on a list cost?',
    content: 'A row costs 0.1 credit plus its model use, 1 credit for every $0.01 — added up over the list and charged as whole credits, at least 1. Rows that fail cost nothing. An agent with steps is charged for the runs of its steps.'
  },
  {
    label: 'Is a failed run charged?',
    content: 'A run holds its credits when it starts. If it fails, they are given back; Credit activity shows them as "failed and given back". A run stopped at its cost limit is charged for the work it did.'
  }
]
</script>

<template>
  <UModal
    v-model:open="open"
    title="How credits work"
    description="A run costs the credits of its model — a long one more: 1 credit for every $0.01 of model use. Deep research and generated images cost more; evals and optimizations cost the runs they make."
    :ui="{ content: 'sm:max-w-3xl' }"
  >
    <template #body>
      <div class="space-y-6">
        <BillingModelPricing />
        <UAccordion
          :items="FAQ"
          :ui="{ trigger: 'text-sm font-medium', body: 'text-sm text-toned' }"
        />
      </div>
    </template>
  </UModal>
</template>
