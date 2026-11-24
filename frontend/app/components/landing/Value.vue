<script setup lang="ts">
// What you get (v3): four promises, each pictured by a small piece of the app
// (direction A of round 3) — a schedule whose newest run turns from running
// to sent, an approval on a phone that gets approved, a run's cost well under
// its limit, an incident that opens after three failures. One 6-second CSS
// loop; it runs only while the section is on screen, and under reduced motion
// each picture shows how it ends. Keeps the #features anchor the header links to.
const root = useTemplateRef<HTMLElement>('root')
const onScreen = ref(false)
let observer: IntersectionObserver | undefined
onMounted(() => {
  observer = new IntersectionObserver(([e]) => (onScreen.value = !!e?.isIntersecting), { threshold: 0.15 })
  if (root.value) observer.observe(root.value)
})
onBeforeUnmount(() => observer?.disconnect())

const PAST_RUNS = [{ when: '18 Nov 08:04', cr: 4 }, { when: '11 Nov 08:03', cr: 3 }]
const COSTS = [{ step: 'web_search', cost: '$0.02' }, { step: 'read 5 pages', cost: '$0.09' }, { step: 'write the digest', cost: '$0.20' }]
const BARS = [70, 55, 80, 65, 75]
const FAILED = [60, 85, 70]
</script>

<template>
  <section
    id="features"
    ref="root"
    aria-labelledby="features-title"
    class="scroll-mt-20 border-y border-default bg-default py-20 sm:py-28"
    :class="!onScreen && 'mini--still'"
  >
    <div class="mx-auto max-w-6xl px-4 sm:px-6">
      <LandingSectionHeading
        id="features-title"
        eyebrow="What you get"
        title="Four things you can count on"
        lead="Not another chat assistant — agents that run as part of your operations, and stay inside the lines you draw."
      />

      <ul
        class="mt-12 grid gap-4 sm:grid-cols-2 lg:grid-cols-4"
        role="list"
      >
        <!-- Runs while you're away: a schedule -->
        <li class="flex flex-col overflow-hidden rounded-2xl border border-default bg-default">
          <div
            class="h-56 bg-blue-50 p-4 dark:bg-blue-500/10"
            aria-hidden="true"
          >
            <div class="mini-card space-y-2 p-3 text-xs">
              <div class="flex items-center justify-between">
                <span class="text-[13px] font-semibold">Weekly News Digest</span>
                <span class="text-muted">Mon 8:00</span>
              </div>
              <div class="mini-new relative h-7 rounded-lg bg-elevated/70">
                <span class="mini-run absolute inset-y-0 left-2 flex items-center text-blue-700 dark:text-blue-300">● Running · today 08:00</span>
                <span class="mini-sent absolute inset-y-0 left-2 flex items-center text-emerald-700 dark:text-emerald-400">✓ Sent · today 08:03 · 4 cr</span>
              </div>
              <div
                v-for="r in PAST_RUNS"
                :key="r.when"
                class="flex h-7 items-center rounded-lg bg-elevated/70 px-2 text-emerald-700 dark:text-emerald-400"
              >
                ✓ Sent · {{ r.when }} · {{ r.cr }} cr
              </div>
              <p class="text-muted">
                Next: Mon 2 Dec, 8:00
              </p>
            </div>
          </div>
          <div class="space-y-1.5 p-5">
            <h3 class="font-semibold">
              Runs while you’re away
            </h3>
            <p class="text-sm leading-6 text-toned">
              On a schedule, from your systems or your site, or 2,000 tasks at a time — with your tools, documents and memory.
            </p>
          </div>
        </li>

        <!-- Asks before anything risky: an approval on a phone -->
        <li class="flex flex-col overflow-hidden rounded-2xl border border-default bg-default">
          <div
            class="relative h-56 bg-amber-50 p-4 dark:bg-amber-500/10"
            aria-hidden="true"
          >
            <div class="mini-card mini-ask absolute inset-x-4 top-4 space-y-1.5 p-3 text-xs">
              <p class="text-[11px] tracking-wide text-muted">
                HEEDPILOT · NOW
              </p>
              <p class="text-[13px] font-semibold">
                Approval needed
              </p>
              <p class="text-toned">
                Refund Assistant wants to email anna@… — “Your refund for order #4821…”
              </p>
              <div class="flex gap-1.5 pt-1">
                <span class="mini-press flex-1 rounded-lg bg-(--ui-color-primary-600) py-1.5 text-center font-semibold text-white">Approve</span>
                <span class="flex-1 rounded-lg border border-default py-1.5 text-center">Reject</span>
              </div>
            </div>
            <div class="mini-card mini-done absolute inset-x-4 top-4 space-y-1.5 p-3 text-xs">
              <p class="text-[11px] tracking-wide text-muted">
                HEEDPILOT · NOW
              </p>
              <p class="text-[13px] font-semibold text-emerald-700 dark:text-emerald-400">
                Approved ✓ — email sent
              </p>
              <p class="text-toned">
                Refund Assistant · run #1294 carried on from there.
              </p>
            </div>
          </div>
          <div class="space-y-1.5 p-5">
            <h3 class="font-semibold">
              Asks before anything risky
            </h3>
            <p class="text-sm leading-6 text-toned">
              An email, a payment, a delete — it waits for your yes, on your phone too. After reading the web, so does anything that could leak your data.
            </p>
          </div>
        </li>

        <!-- Never over budget: a run's cost -->
        <li class="flex flex-col overflow-hidden rounded-2xl border border-default bg-default">
          <div
            class="h-56 bg-emerald-50 p-4 dark:bg-emerald-500/10"
            aria-hidden="true"
          >
            <div class="mini-card space-y-1.5 p-3 text-xs">
              <div class="flex justify-between">
                <span class="text-[13px] font-semibold">Run cost</span>
                <span class="text-muted">limit $0.50</span>
              </div>
              <div
                v-for="c in COSTS"
                :key="c.step"
                class="flex justify-between text-toned"
              >
                <span>{{ c.step }}</span><span class="tabular-nums">{{ c.cost }}</span>
              </div>
              <div class="h-2 rounded-full bg-emerald-100 dark:bg-emerald-500/20">
                <div class="mini-grow h-full w-[62%] rounded-full bg-emerald-600 dark:bg-emerald-400" />
              </div>
              <div class="flex justify-between">
                <span class="font-semibold tabular-nums">$0.31</span>
                <span class="text-emerald-700 dark:text-emerald-400">well under the limit</span>
              </div>
            </div>
          </div>
          <div class="space-y-1.5 p-5">
            <h3 class="font-semibold">
              Never over budget
            </h3>
            <p class="text-sm leading-6 text-toned">
              Credits per model, a cost limit on every run, an alert when credits run low — or your own model keys.
            </p>
          </div>
        </li>

        <!-- Tells you when it breaks: an incident -->
        <li class="flex flex-col overflow-hidden rounded-2xl border border-default bg-default">
          <div
            class="relative h-56 bg-rose-50 p-4 dark:bg-rose-500/10"
            aria-hidden="true"
          >
            <div class="mini-card space-y-2 p-3 text-xs">
              <p class="text-[11px] font-bold tracking-wide text-rose-700 dark:text-rose-400">
                OPEN · 3 RUNS IN A ROW FAILED
              </p>
              <p class="text-[13px] font-semibold">
                Support Reply Drafter
              </p>
              <div class="flex h-11 items-end gap-1">
                <span
                  v-for="(h, i) in BARS"
                  :key="`ok-${i}`"
                  class="flex-1 rounded-sm bg-emerald-600 dark:bg-emerald-400"
                  :style="{ height: `${h}%` }"
                />
                <span
                  v-for="(h, i) in FAILED"
                  :key="`fail-${i}`"
                  class="mini-fail flex-1 rounded-sm bg-rose-600"
                  :style="{ '--h': `${h}%`, 'height': `${h}%`, 'animationDelay': `${i * 0.15}s` }"
                />
              </div>
              <p class="text-muted">
                Most often: the help-center API timed out
              </p>
            </div>
            <span class="mini-badge absolute top-3 right-3 rounded-full bg-rose-600 px-2.5 py-1 text-[11px] font-semibold text-white">Emailed you · 09:12</span>
          </div>
          <div class="space-y-1.5 p-5">
            <h3 class="font-semibold">
              Tells you when it breaks
            </h3>
            <p class="text-sm leading-6 text-toned">
              Fails, stops, slows down or overspends — you hear first, in the app, by email or push. Every step is traced.
            </p>
          </div>
        </li>
      </ul>
    </div>
  </section>
</template>

<style scoped>
.mini-card {
  border-radius: 0.75rem;
  border: 1px solid var(--ui-border);
  background: var(--ui-bg);
  box-shadow: 0 12px 30px -14px rgb(15 23 42 / 0.25);
}

/* One 6-second loop for the four pictures. */
.mini-new { animation: mini-new 6s ease infinite; }
.mini-run { animation: mini-first 6s step-end infinite; }
.mini-sent { animation: mini-second 6s step-end infinite; }
.mini-ask { animation: mini-first 6s step-end infinite; }
.mini-done { animation: mini-second 6s step-end infinite; }
.mini-press { animation: mini-press 6s ease infinite; }
.mini-grow { animation: mini-grow 6s cubic-bezier(0.3, 0.6, 0.2, 1) infinite; }
.mini-fail { animation: mini-fail 6s ease infinite; }
.mini-badge { animation: mini-badge 6s cubic-bezier(0.2, 1.4, 0.4, 1) infinite; }
.mini--still * { animation-play-state: paused !important; }

@keyframes mini-new { 0%, 8% { opacity: 0; transform: translateY(-6px); } 16%, 100% { opacity: 1; transform: none; } }
@keyframes mini-first { 0% { opacity: 1; visibility: visible; } 50% { opacity: 0; visibility: hidden; } }
@keyframes mini-second { 0% { opacity: 0; visibility: hidden; } 50% { opacity: 1; visibility: visible; } }
@keyframes mini-press { 0%, 40% { transform: none; } 45% { transform: scale(0.92); } 50%, 100% { transform: none; } }
@keyframes mini-grow { 0% { width: 0; } 60%, 100% { width: 62%; } }
@keyframes mini-fail { 0%, 55% { background: var(--ui-border-accented); height: 20%; } 62%, 100% { height: var(--h); } }
@keyframes mini-badge { 0%, 70% { opacity: 0; transform: scale(0.6); } 78%, 100% { opacity: 1; transform: none; } }

/* Reduced motion: each picture shows how it ends. */
@media (prefers-reduced-motion: reduce) {
  .mini-new, .mini-run, .mini-sent, .mini-ask, .mini-done, .mini-press, .mini-grow, .mini-fail, .mini-badge { animation: none; }
  .mini-run, .mini-ask { visibility: hidden; }
}
</style>
