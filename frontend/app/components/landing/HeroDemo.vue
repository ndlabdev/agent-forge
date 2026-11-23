<script setup lang="ts">
// The hero's picture: a run as the app shows it — steps appear, a risky step
// waits for a person, it is approved, the run finishes — then it starts over.
// Built from the app's own look (HTML/CSS: sharp, light, follows dark mode),
// not a screenshot or a video. With reduced motion, the finished run shows
// at once. The names in it are examples (docs/LANDING_PLAN.md §11.5).

interface Step {
  icon: string
  tool: string
  text: string
}

const steps: Step[] = [
  { icon: 'i-lucide-globe', tool: 'http_request', text: 'Looked up order #4821 in the store’s API' },
  { icon: 'i-lucide-book-open', tool: 'search_knowledge', text: 'Found the refund policy in the Help Center (cited)' }
]

// 0..2: steps shown · 3: waiting for approval · 4: approved · 5: done
const stage = ref(steps.length + 3)
const reduced = ref(true)
// It holds still while someone looks closely (hover / focus) and while it's
// off screen or in a background tab, and picks up where it was.
const held = ref(false)
const visible = ref(true)
const root = useTemplateRef<HTMLElement>('root')
let timer: ReturnType<typeof setTimeout> | undefined
let observer: IntersectionObserver | undefined

const DURATIONS = [700, 900, 900, 2600, 1100, 3200]

function next() {
  if (held.value || !visible.value || document.visibilityState !== 'visible') {
    timer = setTimeout(next, 400)
    return
  }
  stage.value = stage.value >= DURATIONS.length - 1 ? 0 : stage.value + 1
  timer = setTimeout(next, DURATIONS[stage.value])
}

onMounted(() => {
  reduced.value = window.matchMedia('(prefers-reduced-motion: reduce)').matches
  if (reduced.value) return
  observer = new IntersectionObserver(([entry]) => {
    visible.value = !!entry?.isIntersecting
  }, { threshold: 0.2 })
  if (root.value) observer.observe(root.value)
  stage.value = 0
  timer = setTimeout(next, DURATIONS[0])
})
onBeforeUnmount(() => {
  clearTimeout(timer)
  observer?.disconnect()
})

const shownSteps = computed(() => steps.slice(0, Math.min(stage.value, steps.length)))
const waiting = computed(() => stage.value === steps.length + 1)
const approved = computed(() => stage.value >= steps.length + 2)
const done = computed(() => stage.value >= steps.length + 3)
</script>

<template>
  <figure
    ref="root"
    class="relative mx-auto w-full max-w-xl text-left"
    aria-label="A Heedpilot run: the agent works through its steps, waits for a person to approve sending an email, then finishes."
    @mouseenter="held = true"
    @mouseleave="held = false"
  >
    <div class="rounded-2xl border border-default bg-default/90 shadow-2xl shadow-primary/10 backdrop-blur">
      <!-- Window bar -->
      <div class="flex items-center gap-2 border-b border-default px-4 py-3">
        <span class="size-2.5 rounded-full bg-red-400/80" />
        <span class="size-2.5 rounded-full bg-amber-400/80" />
        <span class="size-2.5 rounded-full bg-emerald-400/80" />
        <span class="ml-3 truncate text-xs text-muted">Support triage · run #1294</span>
        <!-- Badge colours chosen for WCAG AA contrast (4.5:1) in both themes -->
        <span
          class="ml-auto inline-flex items-center rounded-md px-1.5 py-0.5 text-[11px] font-medium"
          :class="done
            ? 'bg-emerald-100 text-emerald-800 dark:bg-emerald-500/15 dark:text-emerald-300'
            : waiting
              ? 'bg-amber-100 text-amber-800 dark:bg-amber-500/15 dark:text-amber-300'
              : 'bg-sky-100 text-sky-800 dark:bg-sky-500/15 dark:text-sky-300'"
        >
          <span
            v-if="!done"
            class="hero-dot mr-1.5 size-1.5 rounded-full bg-current"
            aria-hidden="true"
          />{{ done ? 'Completed' : waiting ? 'Awaiting approval' : 'Running' }}
        </span>
      </div>

      <div class="space-y-3 p-4 sm:p-5 min-h-[19rem]">
        <p class="text-sm">
          <span class="font-medium">Task:</span>
          <span class="text-muted"> Customer asks for a refund on order #4821 — handle it.</span>
        </p>

        <TransitionGroup
          tag="ol"
          name="step"
          class="space-y-2"
        >
          <li
            v-for="(step, i) in shownSteps"
            :key="step.tool"
            class="flex items-start gap-3 rounded-lg bg-muted/40 px-3 py-2"
          >
            <UIcon
              :name="step.icon"
              class="mt-0.5 size-4 shrink-0 text-primary"
            />
            <div class="min-w-0 text-sm">
              <code class="text-xs text-muted">{{ i + 1 }} · {{ step.tool }}</code>
              <p>{{ step.text }}</p>
            </div>
            <UIcon
              name="i-lucide-check"
              class="ml-auto mt-0.5 size-4 shrink-0 text-emerald-500"
            />
          </li>
        </TransitionGroup>

        <!-- The risky step: a person decides -->
        <Transition name="step">
          <div
            v-if="stage > steps.length"
            class="rounded-xl border p-3 text-sm transition-colors"
            :class="approved ? 'border-emerald-500/40 bg-emerald-500/5' : 'hero-ring border-amber-500/50 bg-amber-500/10'"
          >
            <div class="flex items-center gap-2">
              <UIcon
                :name="approved ? 'i-lucide-shield-check' : 'i-lucide-shield-alert'"
                class="size-4 shrink-0"
                :class="approved ? 'text-emerald-500' : 'text-amber-500'"
              />
              <p class="font-medium">
                {{ approved ? 'Approved by Maya — from her phone' : 'Wants to send an email to the customer' }}
              </p>
            </div>
            <p class="mt-1 pl-6 text-xs text-toned">
              email_send · to: customer · “We've issued a full refund for order #4821…”
            </p>
            <div
              v-if="!approved"
              class="mt-3 flex gap-2 pl-6"
            >
              <span class="rounded-md bg-(--ui-color-primary-600) px-3 py-1 text-xs font-medium text-white">Approve</span>
              <span class="rounded-md border border-default px-3 py-1 text-xs">Reject</span>
            </div>
          </div>
        </Transition>

        <Transition name="step">
          <p
            v-if="done"
            class="flex items-center gap-2 text-sm text-emerald-700 dark:text-emerald-300"
          >
            <UIcon
              name="i-lucide-circle-check"
              class="size-4"
            />
            Email sent · 3 steps, one approved
          </p>
        </Transition>
      </div>
    </div>

    <!-- The phone, where the approval arrives (desktop only: on a phone, the page is the phone) -->
    <Transition name="pop">
      <div
        v-if="waiting"
        aria-hidden="true"
        class="absolute -right-36 bottom-2 hidden w-44 rounded-[1.75rem] border-4 border-neutral-800 bg-default p-3 shadow-2xl xl:block dark:border-neutral-600"
      >
        <div class="mx-auto mb-2 h-1 w-10 rounded-full bg-neutral-300 dark:bg-neutral-700" />
        <p class="text-[10px] font-semibold uppercase tracking-wide text-muted">
          Heedpilot · now
        </p>
        <p class="mt-1 text-xs font-medium">
          Approval needed
        </p>
        <p class="text-[11px] text-muted">
          Support triage wants to send an email
        </p>
        <div class="mt-2 grid grid-cols-2 gap-1">
          <span class="rounded bg-(--ui-color-primary-600) py-1 text-center text-[10px] font-medium text-white">Approve</span>
          <span class="rounded border border-default py-1 text-center text-[10px]">Reject</span>
        </div>
      </div>
    </Transition>
  </figure>
</template>

<style scoped>
.step-enter-active,
.pop-enter-active {
  transition: opacity 0.35s ease, transform 0.35s ease;
}
.step-leave-active,
.pop-leave-active {
  transition: opacity 0.2s ease;
}
.step-enter-from {
  opacity: 0;
  transform: translateY(6px);
}
.pop-enter-from {
  opacity: 0;
  transform: translateY(12px) scale(0.96);
}
.step-leave-to,
.pop-leave-to {
  opacity: 0;
}
/* The card waiting for a person rings; the status dot blinks while it runs. */
@keyframes hero-ring {
  0% { box-shadow: 0 0 0 0 rgb(245 158 11 / 0.45); }
  70% { box-shadow: 0 0 0 12px rgb(245 158 11 / 0); }
  100% { box-shadow: 0 0 0 0 rgb(245 158 11 / 0); }
}
@keyframes hero-blink { 50% { opacity: 0.25; } }
.hero-ring { animation: hero-ring 1.6s ease-out infinite; }
.hero-dot { display: inline-block; animation: hero-blink 1s step-end infinite; }
@media (prefers-reduced-motion: reduce) {
  .step-enter-active, .pop-enter-active, .step-leave-active, .pop-leave-active { transition: none; }
  .hero-ring, .hero-dot { animation: none; }
}
</style>
