<script setup lang="ts">
import { TOUR } from '~/utils/landing'

// The app, not a mock-up (docs/LANDING_PLAN.md, v3 direction A): real screens
// (public/landing/tour, light and dark) one at a time — a tab per part of the
// product, cross-fading, moving on by itself every few seconds. It stops on
// hover or focus, off screen, in a background tab and under reduced motion; the
// tabs are a real tablist (arrow keys, Home/End). Every caption is in the page
// for search engines.
const INTERVAL_MS = 6500

const active = ref(0)
const paused = ref(false)
const visible = ref(false)
const reduced = ref(true)
const root = useTemplateRef<HTMLElement>('root')
const tabs = useTemplateRef<HTMLButtonElement[]>('tabs')
let timer: ReturnType<typeof setInterval> | undefined
let observer: IntersectionObserver | undefined

const running = computed(() => !reduced.value && !paused.value && visible.value && !zoomed.value)
// The full-size screen, to read every word.
const zoomed = ref(false)
// The screen's frame follows the picture's shape (within limits), so a tall
// screen isn't shrunk into a wide box — on a phone it fills the width.
const wide = ref(true)
const stageRatio = computed(() => {
  const item = TOUR[active.value]!
  const ratio = item.w / item.h
  return wide.value ? Math.min(Math.max(ratio, 1.05), 1.6) : Math.min(Math.max(ratio, 0.68), 2.2)
})
// Restarts the progress bar's animation each time the tab changes or it resumes.
const cycle = ref(0)

function go(i: number) {
  active.value = (i + TOUR.length) % TOUR.length
  cycle.value++
}

function tick() {
  if (running.value && document.visibilityState === 'visible') go(active.value + 1)
}

function onKey(event: KeyboardEvent, i: number) {
  const step = { ArrowDown: 1, ArrowRight: 1, ArrowUp: -1, ArrowLeft: -1 }[event.key]
  let next: number | undefined
  if (step) next = i + step
  else if (event.key === 'Home') next = 0
  else if (event.key === 'End') next = TOUR.length - 1
  if (next === undefined) return
  event.preventDefault()
  go(next)
  tabs.value?.[active.value]?.focus()
}

watch(running, (on) => {
  clearInterval(timer)
  if (on) {
    cycle.value++
    timer = setInterval(tick, INTERVAL_MS)
  }
})

onMounted(() => {
  reduced.value = window.matchMedia('(prefers-reduced-motion: reduce)').matches
  const lg = window.matchMedia('(min-width: 1024px)')
  wide.value = lg.matches
  lg.addEventListener('change', e => (wide.value = e.matches))
  observer = new IntersectionObserver(([entry]) => {
    visible.value = !!entry?.isIntersecting
  }, { threshold: 0.35 })
  if (root.value) observer.observe(root.value)
})
onBeforeUnmount(() => {
  clearInterval(timer)
  observer?.disconnect()
})
</script>

<template>
  <section
    id="tour"
    ref="root"
    aria-labelledby="tour-title"
    class="scroll-mt-20 bg-elevated/40 py-20 sm:py-28"
  >
    <div class="mx-auto max-w-6xl px-4 sm:px-6">
      <LandingSectionHeading
        id="tour-title"
        eyebrow="See it working"
        title="The app, not a mock-up"
        lead="Real screens from Heedpilot: a team of agents at work, a person saying yes, tests that say what got worse, and guardrails that hold."
      />

      <div
        class="mt-10 grid gap-6 lg:grid-cols-[minmax(0,17rem)_minmax(0,1fr)] lg:gap-8"
        @mouseenter="paused = true"
        @mouseleave="paused = false"
        @focusin="paused = true"
        @focusout="paused = false"
      >
        <!-- The parts: a row of chips on a phone, a list beside the screen otherwise -->
        <div
          role="tablist"
          aria-label="Parts of the app"
          aria-orientation="vertical"
          class="-mx-4 flex gap-2 overflow-x-auto px-4 pb-1 lg:mx-0 lg:flex-col lg:overflow-visible lg:px-0"
        >
          <button
            v-for="(item, i) in TOUR"
            :id="`tour-tab-${item.id}`"
            ref="tabs"
            :key="item.id"
            type="button"
            role="tab"
            :aria-selected="active === i"
            :aria-controls="`tour-panel-${item.id}`"
            :tabindex="active === i ? 0 : -1"
            class="shrink-0 rounded-xl border px-4 py-3 text-left transition-colors lg:w-full"
            :class="active === i
              ? 'border-primary/30 bg-default shadow-lg shadow-primary/5'
              : 'border-transparent hover:bg-default/60'"
            @click="go(i)"
            @keydown="onKey($event, i)"
          >
            <span class="flex items-center gap-2 text-sm font-semibold whitespace-nowrap lg:whitespace-normal">
              <UIcon
                :name="item.icon"
                class="size-4 shrink-0"
                :class="active === i ? 'text-primary' : 'text-muted'"
                aria-hidden="true"
              />
              {{ item.title }}
            </span>
            <span
              class="mt-1.5 hidden text-sm leading-6 text-toned"
              :class="active === i && 'lg:block'"
            >{{ item.text }}</span>
            <span
              v-if="active === i"
              class="mt-3 hidden h-0.5 overflow-hidden rounded-full bg-primary/15 lg:block"
              aria-hidden="true"
            >
              <span
                :key="cycle"
                class="tour-bar block h-full bg-primary"
                :class="running ? 'tour-bar--run' : 'tour-bar--full'"
                :style="{ animationDuration: `${INTERVAL_MS}ms` }"
              />
            </span>
          </button>
        </div>

        <!-- The screen -->
        <div class="min-w-0">
          <p class="mb-3 text-sm leading-6 text-toned lg:hidden">
            {{ TOUR[active]!.text }}
          </p>
          <div class="overflow-hidden rounded-2xl border border-default bg-default shadow-2xl shadow-primary/10">
            <div class="flex items-center gap-2 border-b border-default px-4 py-2.5">
              <span class="size-2.5 rounded-full bg-red-400/80" />
              <span class="size-2.5 rounded-full bg-amber-400/80" />
              <span class="size-2.5 rounded-full bg-emerald-400/80" />
              <span class="ml-3 truncate text-xs text-muted">{{ TOUR[active]!.where }}</span>
              <UButton
                class="ml-auto shrink-0"
                size="xs"
                color="neutral"
                variant="ghost"
                icon="i-lucide-maximize-2"
                label="View full size"
                @click="zoomed = true"
              />
            </div>
            <div
              class="tour-stage relative w-full cursor-zoom-in bg-white transition-[aspect-ratio] duration-500 dark:bg-[#11172b]"
              :style="{ aspectRatio: stageRatio }"
              @click="zoomed = true"
            >
              <div
                v-for="(item, i) in TOUR"
                :id="`tour-panel-${item.id}`"
                :key="item.id"
                role="tabpanel"
                :aria-labelledby="`tour-tab-${item.id}`"
                :aria-hidden="active !== i"
                class="tour-shot absolute inset-0 flex justify-center overflow-hidden"
                :class="[active === i ? 'tour-shot--on' : 'tour-shot--off', item.center ? 'items-center' : 'items-start']"
              >
                <img
                  :src="`/landing/tour/${item.id}-light.webp`"
                  :alt="item.alt"
                  :width="item.w"
                  :height="item.h"
                  :loading="i === 0 ? 'eager' : 'lazy'"
                  decoding="async"
                  class="max-h-full w-auto max-w-full object-contain dark:hidden"
                >
                <img
                  :src="`/landing/tour/${item.id}-dark.webp`"
                  alt=""
                  :width="item.w"
                  :height="item.h"
                  loading="lazy"
                  decoding="async"
                  class="hidden max-h-full w-auto max-w-full object-contain dark:block"
                >
              </div>
            </div>
          </div>
        </div>
      </div>
    </div>

    <UModal
      v-model:open="zoomed"
      :title="TOUR[active]!.title"
      :description="TOUR[active]!.text"
      :ui="{ content: 'max-w-6xl' }"
    >
      <template #body>
        <img
          :src="`/landing/tour/${TOUR[active]!.id}-light.webp`"
          :alt="TOUR[active]!.alt"
          class="mx-auto h-auto w-full rounded-lg dark:hidden"
        >
        <img
          :src="`/landing/tour/${TOUR[active]!.id}-dark.webp`"
          alt=""
          class="mx-auto hidden h-auto w-full rounded-lg dark:block"
        >
      </template>
    </UModal>
  </section>
</template>

<style scoped>
.tour-shot {
  transition: opacity 0.6s ease, transform 0.9s cubic-bezier(0.2, 0.7, 0.2, 1);
}
.tour-shot--on { opacity: 1; transform: none; }
.tour-shot--off { opacity: 0; transform: scale(1.02) translateY(8px); pointer-events: none; }
@keyframes tour-fill { from { width: 0 } to { width: 100% } }
.tour-bar--run { animation-name: tour-fill; animation-timing-function: linear; animation-fill-mode: both; }
.tour-bar--full { width: 100%; }
@media (prefers-reduced-motion: reduce) {
  .tour-shot { transition: none; }
  .tour-shot--off { transform: none; }
}
</style>
