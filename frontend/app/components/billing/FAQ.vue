<script setup lang="ts">
const FAQ_ITEMS = [
  {
    label: 'Do credits expire?',
    content: 'No. Purchased credits never expire and remain in your account until used.'
  },
  {
    label: 'What happens if I run out of credits?',
    content: 'Your agents will pause until you add more credits. You can buy a credit pack anytime — no subscription required.'
  },
  {
    label: 'Can I change my plan later?',
    content: 'Yes. You can upgrade or downgrade at any time. When upgrading, you\'ll be charged the prorated difference. When downgrading, remaining credit from your current billing cycle will be applied to the next one.'
  },
  {
    label: 'Do subscription credits roll over?',
    content: 'Monthly included credits reset each billing cycle and do not roll over. Purchased credit packs are separate and never expire.'
  },
  {
    label: 'How do refunds work?',
    content: 'Credit pack purchases are non-refundable. For subscription refunds, contact support within 7 days of being charged.'
  },
  {
    label: 'How is credit usage calculated?',
    content: 'Each agent run costs a fixed number of credits based on the model used: Haiku (1 credit), Sonnet (3 credits), Opus (15 credits). See the Model Pricing section above for details.'
  }
]
</script>

<template>
  <section class="space-y-4">
    <div class="px-1">
      <h2 class="text-sm font-semibold">
        Frequently Asked Questions
      </h2>
      <p class="text-xs text-muted mt-0.5">
        Common questions about billing & credits
      </p>
    </div>

    <UAccordion
      :items="FAQ_ITEMS"
      :ui="{
        content: 'text-xs text-muted leading-relaxed'
      }"
    />
  </section>
</template>
