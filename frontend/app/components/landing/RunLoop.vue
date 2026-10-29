<script setup lang="ts">
import { RUN_STEPS } from '~/utils/landing'

// A run, end to end (replaces "How it works"; keeps its #how-it-works anchor):
// five steps with the Weekly News Digest template as the example, then its
// real email approval from the app (public/landing/approval.webp, the demo account).
const ASK = 2
</script>

<template>
  <section
    id="how-it-works"
    aria-labelledby="how-title"
    class="scroll-mt-20 bg-slate-50 py-20 sm:py-28 dark:bg-slate-900/40"
  >
    <div class="mx-auto max-w-6xl px-4 sm:px-6">
      <LandingSectionHeading
        id="how-title"
        eyebrow="How a run works"
        title="From a trigger to a result you trust"
        lead="The Weekly News Digest template, start to finish — every agent runs this way."
        center
      />
      <ol class="mt-14 grid gap-4 sm:grid-cols-2 lg:grid-cols-5">
        <li
          v-for="(step, i) in RUN_STEPS"
          :key="step.title"
          class="flex flex-col gap-2 rounded-2xl border p-5"
          :class="i === ASK
            ? 'border-amber-300 bg-amber-50 dark:border-amber-500/40 dark:bg-amber-500/10'
            : 'border-default bg-default'"
        >
          <div class="flex items-center gap-2">
            <span class="flex size-7 shrink-0 items-center justify-center rounded-full bg-(--ui-color-primary-600) text-xs font-semibold text-white">
              {{ i + 1 }}
            </span>
            <UIcon
              :name="step.icon"
              class="size-4 text-primary"
              aria-hidden="true"
            />
          </div>
          <h3 class="font-semibold">
            {{ step.title }}
          </h3>
          <p class="text-sm text-muted text-pretty">
            {{ step.text }}
          </p>
          <p class="mt-auto rounded-lg bg-muted/60 px-2.5 py-2 text-xs text-toned">
            <span class="sr-only">Example: </span>{{ step.example }}
          </p>
        </li>
      </ol>

      <figure class="mx-auto mt-14 max-w-3xl">
        <img
          src="/landing/approval.webp"
          width="1536"
          height="836"
          loading="lazy"
          decoding="async"
          alt="An approval card in Heedpilot: the Weekly News Digest's send step wants to email team@example.com the “Weekly AI Agents News Digest” — the recipient, subject and message shown, with Approve and Reject buttons."
          class="w-full rounded-2xl border border-default shadow-xl shadow-primary/5"
        >
        <figcaption class="mt-3 text-center text-sm text-muted">
          From the app: the Weekly News Digest’s email, waiting for a yes before it goes out.
        </figcaption>
      </figure>
    </div>
  </section>
</template>
