<script setup lang="ts">
import { PLANS } from '~/utils/plans'

// S10: the three plans (utils/plans — one source with the billing page).
// On /pricing the page has its own h1, so the heading and the
// "compare" link are left out there.
withDefaults(defineProps<{ standalone?: boolean }>(), { standalone: false })

const nameOf = (key: string | null) => PLANS.find(plan => plan.key === key)?.name
</script>

<template>
  <section
    :id="standalone ? undefined : 'pricing'"
    :aria-labelledby="standalone ? undefined : 'pricing-title'"
    :aria-label="standalone ? 'Plans' : undefined"
    class="scroll-mt-20"
    :class="standalone ? 'pb-12' : 'py-20 sm:py-28'"
  >
    <div class="mx-auto max-w-6xl px-4 sm:px-6">
      <LandingSectionHeading
        v-if="!standalone"
        id="pricing-title"
        eyebrow="Pricing"
        title="Start free. Upgrade when it goes to work."
        lead="Every plan has approvals, knowledge bases, schedules and evals. Paid plans add every model, more room, and the ways to ship."
        center
      />
      <ul
        class="grid gap-6 md:grid-cols-3"
        :class="!standalone && 'mt-14'"
      >
        <!-- On a phone the recommended plan comes first -->
        <li
          v-for="plan in PLANS"
          :key="plan.key"
          class="relative flex flex-col rounded-2xl border bg-default p-6 sm:p-8"
          :class="plan.highlight ? 'order-first border-primary shadow-xl shadow-primary/10 ring-1 ring-primary md:order-none' : 'border-default'"
        >
          <p
            v-if="plan.highlight"
            class="absolute -top-3 left-6 rounded-full bg-(--ui-color-primary-600) px-2.5 py-0.5 text-xs font-medium text-white"
          >
            Recommended
          </p>
          <!-- h2 under /pricing's h1, h3 under this section's h2 -->
          <component
            :is="standalone ? 'h2' : 'h3'"
            class="text-lg font-semibold"
          >
            {{ plan.name }}
          </component>
          <p class="mt-1 text-sm text-muted">
            {{ plan.desc }}
          </p>
          <p class="mt-6 flex items-baseline gap-1">
            <span class="text-4xl font-bold tracking-tight tabular-nums">{{ plan.price }}</span>
            <span class="text-sm text-muted">{{ plan.period === 'forever' ? 'forever' : 'per month' }}</span>
          </p>
          <p class="mt-2 text-sm">
            <span class="font-medium tabular-nums">{{ plan.credits }} credits</span>
            <span class="text-muted"> {{ plan.creditsNote === 'one-time' ? 'once' : 'a month' }} · {{ plan.creditsHint }}</span>
          </p>
          <UButton
            to="/register"
            size="lg"
            block
            :label="plan.key === 'free' ? 'Start free' : `Start with ${plan.name}`"
            :color="plan.highlight ? 'primary' : 'neutral'"
            :variant="plan.highlight ? 'solid' : 'outline'"
            class="mt-6"
          />
          <p
            v-if="plan.inheritsFrom"
            class="mt-6 text-xs font-medium tracking-wide text-muted uppercase"
          >
            Everything in {{ nameOf(plan.inheritsFrom) }}, plus
          </p>
          <ul
            class="space-y-3 text-sm"
            :class="plan.inheritsFrom ? 'mt-3' : 'mt-6'"
          >
            <li
              v-for="line in plan.highlights"
              :key="line"
              class="flex gap-2.5"
            >
              <UIcon
                name="i-lucide-check"
                class="mt-0.5 size-4 shrink-0 text-primary"
                aria-hidden="true"
              />
              {{ line }}
            </li>
          </ul>
        </li>
      </ul>
      <p class="mx-auto mt-10 max-w-3xl text-center text-sm text-muted text-pretty">
        A run costs 1 credit on a fast model, 3 on Claude Sonnet, GPT-5.4 Mini or Gemini Flash, and 5 on Claude Opus.
        Bring your own Anthropic, OpenAI or Google key and those runs use no model credits.
        Paid plans start from your account’s Billing page, after you sign up.
      </p>
      <p
        v-if="!standalone"
        class="mt-4 text-center"
      >
        <ULink
          to="/pricing"
          class="inline-flex items-center gap-1 text-sm font-medium text-primary"
        >
          Compare all plans
          <UIcon
            name="i-lucide-arrow-right"
            class="size-4"
            aria-hidden="true"
          />
        </ULink>
      </p>
    </div>
  </section>
</template>
