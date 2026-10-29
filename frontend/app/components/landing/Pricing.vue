<script setup lang="ts">
import { PLANS } from '~/utils/plans'

// S10: the three plans (utils/plans — one source with the billing page).
// On /pricing the page has its own h1, so the heading and the
// "compare" link are left out there.
withDefaults(defineProps<{ standalone?: boolean }>(), { standalone: false })

const nameOf = (key: string | null) => PLANS.find(plan => plan.key === key)?.name

// Under the cards: how credits work, in three short notes.
const NOTES = [
  { icon: 'i-lucide-coins', text: 'A run costs 1 credit on a fast model, 3 on Sonnet-class models, 5 on Opus-class.' },
  { icon: 'i-lucide-key-round', text: 'Use your own Anthropic, OpenAI or Google key, and those runs cost no model credits.' },
  { icon: 'i-lucide-arrow-up-right', text: 'Start free, then upgrade any time from Plan & credits in the app.' }
]
</script>

<template>
  <section
    :id="standalone ? undefined : 'pricing'"
    :aria-labelledby="standalone ? undefined : 'pricing-title'"
    :aria-label="standalone ? 'Plans' : undefined"
    class="scroll-mt-20"
    :class="standalone ? 'pb-12' : 'bg-[radial-gradient(45%_40%_at_50%_55%,rgb(59_130_246/0.10),transparent_70%)] py-20 sm:py-28 dark:bg-[radial-gradient(45%_40%_at_50%_55%,rgb(99_102_241/0.16),transparent_70%)]'"
  >
    <div class="mx-auto max-w-6xl px-4 sm:px-6">
      <LandingSectionHeading
        v-if="!standalone"
        id="pricing-title"
        eyebrow="Pricing"
        title="Start free. Upgrade when it goes to work."
        lead="Every plan has approvals, knowledge bases and schedules. Paid plans add every model, evals, more room, and the ways to ship."
        center
      />
      <!-- From lg the cards share rows (subgrid), so name, price, credits,
           button and list line up across all three. -->
      <ul
        class="mx-auto grid max-w-xl gap-6 lg:max-w-none lg:grid-cols-3 lg:gap-y-0"
        :class="!standalone && 'mt-14'"
      >
        <!-- On a phone the recommended plan comes first -->
        <li
          v-for="plan in PLANS"
          :key="plan.key"
          class="relative flex flex-col rounded-2xl border bg-default p-6 sm:p-8 lg:row-span-5 lg:grid lg:grid-rows-subgrid"
          :class="plan.highlight ? 'order-first border-primary shadow-xl shadow-primary/10 ring-1 ring-primary lg:order-none' : 'border-default'"
        >
          <p
            v-if="plan.highlight"
            class="absolute -top-3 left-6 rounded-full bg-(--ui-color-primary-600) px-2.5 py-0.5 text-xs font-medium text-white"
          >
            Recommended
          </p>

          <div>
            <!-- h2 under /pricing's h1, h3 under this section's h2 -->
            <component
              :is="standalone ? 'h2' : 'h3'"
              class="text-lg font-semibold"
            >
              {{ plan.name }}
            </component>
            <p class="mt-1 text-sm text-muted text-pretty">
              {{ plan.desc }}
            </p>
          </div>

          <div class="mt-6">
            <p class="flex items-baseline gap-1.5">
              <span class="text-4xl font-bold tracking-tight tabular-nums">{{ plan.price }}</span>
              <span class="text-sm text-muted">{{ plan.period === 'forever' ? 'forever' : '/ month' }}</span>
            </p>
            <div class="mt-4 rounded-xl bg-muted/60 px-4 py-3">
              <p class="text-sm font-semibold tabular-nums">
                {{ plan.credits }} credits
                <span class="font-normal text-muted">
                  {{ plan.creditsNote === 'one-time' ? 'to start' : 'every month' }}
                </span>
              </p>
              <p class="mt-0.5 text-xs text-muted">
                {{ plan.creditsHint }}
              </p>
            </div>
          </div>

          <UButton
            to="/register"
            size="lg"
            block
            :label="plan.key === 'free' ? 'Start free' : `Start with ${plan.name}`"
            :color="plan.highlight ? 'primary' : 'neutral'"
            :variant="plan.highlight ? 'solid' : 'outline'"
            class="mt-6 self-start"
          />

          <p class="mt-8 border-t border-default pt-6 text-xs font-semibold tracking-wide text-muted uppercase">
            {{ plan.inheritsFrom ? `Everything in ${nameOf(plan.inheritsFrom)}, plus` : 'Includes' }}
          </p>

          <ul class="mt-4 space-y-3 text-sm">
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
              <span>{{ line }}</span>
            </li>
          </ul>
        </li>
      </ul>

      <ul class="mx-auto mt-12 grid max-w-5xl gap-4 text-sm text-muted sm:grid-cols-3 sm:gap-8">
        <li
          v-for="note in NOTES"
          :key="note.icon"
          class="flex gap-3"
        >
          <UIcon
            :name="note.icon"
            class="mt-0.5 size-4 shrink-0 text-primary"
            aria-hidden="true"
          />
          <span class="text-pretty">{{ note.text }}</span>
        </li>
      </ul>
      <p
        v-if="!standalone"
        class="mt-8 text-center"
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
