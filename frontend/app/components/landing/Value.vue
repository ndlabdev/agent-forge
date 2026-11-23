<script setup lang="ts">
// What you get (v3, direction V2): four promises, each with a small moving
// picture of it — a schedule that fires, a risky action waiting at a gate, a
// cost that stops at its limit, a heartbeat that opens an incident. Plain CSS
// loops: they run only while the section is on screen and not at all under
// reduced motion (each picture then shows its end state). Keeps the #features
// anchor the header links to.
const root = useTemplateRef<HTMLElement>('root')
const onScreen = ref(false)
let observer: IntersectionObserver | undefined
onMounted(() => {
  observer = new IntersectionObserver(([e]) => (onScreen.value = !!e?.isIntersecting), { threshold: 0.15 })
  if (root.value) observer.observe(root.value)
})
onBeforeUnmount(() => observer?.disconnect())
</script>

<template>
  <section
    id="features"
    ref="root"
    aria-labelledby="features-title"
    class="promises scroll-mt-20 border-y border-default bg-default py-20 sm:py-28"
    :class="!onScreen && 'promises--still'"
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
        <!-- Runs while you're away -->
        <li class="flex flex-col overflow-hidden rounded-2xl border border-default bg-default">
          <div
            class="relative flex h-40 items-center justify-center bg-blue-50 dark:bg-blue-500/10"
            aria-hidden="true"
          >
            <div class="relative size-22 rounded-full border-3 border-blue-300 bg-default dark:border-blue-400/50">
              <span class="pr-hand absolute left-[calc(50%-1.5px)] top-2.5 h-9 w-[3px] rounded-full bg-blue-600 dark:bg-blue-400" />
              <span class="absolute left-[calc(50%-4px)] top-[calc(50%-4px)] size-2 rounded-full bg-blue-600 dark:bg-blue-400" />
            </div>
            <span class="pr-pop absolute right-3 bottom-3 rounded-full border border-blue-200 bg-default px-2.5 py-1 text-xs text-blue-900 dark:border-blue-500/30 dark:text-blue-200">Mon 8:00 · digest sent</span>
          </div>
          <div class="space-y-1.5 p-5">
            <h3 class="font-semibold">
              Runs while you’re away
            </h3>
            <p class="text-sm leading-6 text-toned">
              On a schedule, from your systems or your site, or 500 tasks at a time — with your tools, documents and memory.
            </p>
          </div>
        </li>

        <!-- Asks before anything risky -->
        <li class="flex flex-col overflow-hidden rounded-2xl border border-default bg-default">
          <div
            class="flex h-40 items-center justify-center gap-2.5 bg-amber-50 dark:bg-amber-500/10"
            aria-hidden="true"
          >
            <span class="pr-slide rounded-lg border border-default bg-default px-2.5 py-1.5 font-mono text-xs">email_send</span>
            <span class="pr-gate relative inline-flex h-10 w-28 items-center justify-center rounded-lg text-[13px] font-semibold">
              <span class="pr-g1 absolute">Waiting for you</span>
              <span class="pr-g2 absolute">Approved ✓</span>
            </span>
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

        <!-- Never over budget -->
        <li class="flex flex-col overflow-hidden rounded-2xl border border-default bg-default">
          <div
            class="flex h-40 flex-col justify-center gap-3 bg-emerald-50 px-6 dark:bg-emerald-500/10"
            aria-hidden="true"
          >
            <div class="relative h-3.5 rounded-full bg-emerald-100 dark:bg-emerald-500/20">
              <div class="pr-fill h-full w-[78%] rounded-full bg-emerald-600 dark:bg-emerald-400" />
              <span class="absolute -top-2 -bottom-2 left-[78%] border-l-2 border-dashed border-emerald-800 dark:border-emerald-300" />
            </div>
            <span class="pr-cap text-xs text-emerald-900 dark:text-emerald-200">Stopped at the $0.50 limit for this run</span>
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

        <!-- Tells you when it breaks -->
        <li class="flex flex-col overflow-hidden rounded-2xl border border-default bg-default">
          <div
            class="relative flex h-40 items-center justify-center bg-rose-50 dark:bg-rose-500/10"
            aria-hidden="true"
          >
            <svg
              width="210"
              height="70"
              viewBox="0 0 210 70"
              class="max-w-[80%]"
            >
              <path
                class="pr-beat"
                d="M0 40 H50 L60 30 L70 46 L80 40 H120 L130 8 L140 62 L150 40 H210"
                fill="none"
                stroke="currentColor"
                stroke-width="2.5"
                stroke-linejoin="round"
                style="color: rgb(225 29 72)"
              />
            </svg>
            <span class="pr-bell absolute top-3 right-3 rounded-full bg-rose-600 px-2.5 py-1 text-xs font-semibold text-white">Incident opened</span>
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
/* One 4-second loop for all four pictures. */
.pr-hand { transform-origin: 50% 100%; animation: pr-sweep 4s linear infinite; }
.pr-pop { animation: pr-pop 4s ease infinite; }
.pr-slide { animation: pr-slide 4s cubic-bezier(0.2, 0.7, 0.2, 1) infinite; }
.pr-gate { animation: pr-gate 4s step-end infinite; }
.pr-g1 { animation: pr-g1 4s step-end infinite; }
.pr-g2 { animation: pr-g2 4s step-end infinite; }
.pr-fill { animation: pr-fill 4s cubic-bezier(0.3, 0.6, 0.2, 1) infinite; }
.pr-cap { animation: pr-cap 4s ease infinite; }
.pr-beat { stroke-dasharray: 420; animation: pr-beat 4s linear infinite; }
.pr-bell { animation: pr-bell 4s cubic-bezier(0.2, 1.4, 0.4, 1) infinite; }

.promises--still * { animation-play-state: paused !important; }

@keyframes pr-sweep { to { transform: rotate(360deg); } }
@keyframes pr-pop { 0%, 55% { opacity: 0; transform: translateY(6px); } 65%, 92% { opacity: 1; transform: none; } 100% { opacity: 0; } }
@keyframes pr-slide { 0% { opacity: 0; transform: translateX(-56px); } 25%, 100% { opacity: 1; transform: none; } }
@keyframes pr-gate {
  0% { background: rgb(254 243 199); color: rgb(146 64 14); }
  50% { background: rgb(220 252 231); color: rgb(22 101 52); }
}
@keyframes pr-g1 { 0% { opacity: 1; } 50% { opacity: 0; } }
@keyframes pr-g2 { 0% { opacity: 0; } 50% { opacity: 1; } }
@keyframes pr-fill { 0% { width: 0; } 70%, 100% { width: 78%; } }
@keyframes pr-cap { 0%, 68% { opacity: 0; } 75%, 100% { opacity: 1; } }
@keyframes pr-beat { from { stroke-dashoffset: 420; } to { stroke-dashoffset: 0; } }
@keyframes pr-bell { 0%, 60% { opacity: 0; transform: scale(0); } 70%, 100% { opacity: 1; transform: none; } }

/* Reduced motion: each picture shows how it ends. */
@media (prefers-reduced-motion: reduce) {
  .pr-hand, .pr-pop, .pr-slide, .pr-gate, .pr-g1, .pr-g2, .pr-fill, .pr-cap, .pr-beat, .pr-bell { animation: none; }
  .pr-gate { background: rgb(220 252 231); color: rgb(22 101 52); }
  .pr-g1 { opacity: 0; }
  .pr-beat { stroke-dasharray: none; }
}
</style>
