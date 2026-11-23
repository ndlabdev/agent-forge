<script setup lang="ts">
// How a run works (v3, direction R1): one flow — what starts a run, the agent
// doing the work, the gate where it asks you, where the result goes — with dots
// running along the links, and how you see it went underneath. Left to right on
// a wide screen, top to bottom on a phone. The dots run only while the section
// is on screen and not under reduced motion. Keeps the #how-it-works anchor.
const TRIGGERS = [
  { icon: 'i-lucide-calendar-clock', label: 'Every Monday, 8:00' },
  { icon: 'i-lucide-webhook', label: 'A webhook from your CRM' },
  { icon: 'i-lucide-message-circle', label: 'A chat on your site' },
  { icon: 'i-lucide-code', label: 'The API — or you' }
]
const OUTPUTS = [
  { icon: 'i-lucide-mail', label: 'An email to the team' },
  { icon: 'i-lucide-send', label: 'A signed callback to your system' },
  { icon: 'i-lucide-message-square-text', label: 'The answer in the chat' },
  { icon: 'i-lucide-file-text', label: 'A live document' }
]
const ABILITIES = ['tools', 'your documents', 'memory', 'other agents']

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
    id="how-it-works"
    ref="root"
    aria-labelledby="how-title"
    class="scroll-mt-20 bg-elevated/40 py-20 sm:py-28"
    :class="!onScreen && 'flow--still'"
  >
    <div class="mx-auto max-w-6xl px-4 sm:px-6">
      <LandingSectionHeading
        id="how-title"
        eyebrow="How a run works"
        title="From a trigger to a result you trust"
        lead="Every agent runs this way — and nothing risky leaves without you."
      />

      <ol
        class="mt-12 flex flex-col items-stretch lg:flex-row lg:items-center"
        aria-label="The steps of a run"
      >
        <!-- 1 · what starts it -->
        <li class="rounded-2xl border border-default bg-default p-4 lg:w-60 lg:shrink-0">
          <p class="mb-3 text-sm font-semibold text-toned">
            1 · Something starts it
          </p>
          <ul
            class="grid gap-2 sm:grid-cols-2 lg:grid-cols-1"
            role="list"
          >
            <li
              v-for="t in TRIGGERS"
              :key="t.label"
              class="flex items-center gap-2 rounded-lg bg-elevated/60 px-3 py-2 text-sm"
            >
              <UIcon
                :name="t.icon"
                class="size-4 shrink-0 text-primary"
                aria-hidden="true"
              />{{ t.label }}
            </li>
          </ul>
        </li>

        <li
          class="flow-link"
          aria-hidden="true"
        >
          <span class="flow-dot" />
        </li>

        <!-- 2 · the agent works -->
        <li class="rounded-2xl border-2 border-primary bg-default p-4 lg:w-60 lg:shrink-0">
          <p class="text-sm font-semibold text-toned">
            2 · It does the work
          </p>
          <p class="mt-1 text-sm leading-6">
            Step by step, within its step and cost limit.
          </p>
          <ul
            class="mt-3 flex flex-wrap gap-1.5"
            role="list"
          >
            <li
              v-for="a in ABILITIES"
              :key="a"
              class="rounded-full bg-primary/10 px-2.5 py-0.5 text-xs text-primary"
            >
              {{ a }}
            </li>
          </ul>
        </li>

        <li
          class="flow-link"
          aria-hidden="true"
        >
          <span class="flow-dot [animation-delay:0.6s]" />
        </li>

        <!-- 3 · it asks you -->
        <li class="flow-gate rounded-2xl border-2 border-amber-400 bg-amber-50 p-4 lg:w-52 lg:shrink-0 dark:border-amber-500/60 dark:bg-amber-500/10">
          <p class="flex items-center gap-1.5 text-sm font-semibold text-amber-900 dark:text-amber-200">
            <UIcon
              name="i-lucide-hand"
              class="size-4"
              aria-hidden="true"
            />3 · It asks you
          </p>
          <p class="mt-1 text-sm leading-6 text-amber-950 dark:text-amber-100">
            Before the actions you chose — on your laptop or your phone. Rejected, it doesn’t happen.
          </p>
          <p class="mt-2 rounded-lg bg-default/70 px-2.5 py-1.5 text-xs text-amber-900 dark:text-amber-200">
            “Email the digest to the team?” · <b>Approve</b>
          </p>
        </li>

        <li
          class="flow-link"
          aria-hidden="true"
        >
          <span class="flow-dot [animation-delay:1.2s]" />
        </li>

        <!-- 4 · where it goes -->
        <li class="rounded-2xl border border-default bg-default p-4 lg:min-w-0 lg:flex-1">
          <p class="mb-3 text-sm font-semibold text-toned">
            4 · It delivers
          </p>
          <ul
            class="grid gap-2 sm:grid-cols-2 lg:grid-cols-1"
            role="list"
          >
            <li
              v-for="o in OUTPUTS"
              :key="o.label"
              class="flex items-center gap-2 rounded-lg bg-elevated/60 px-3 py-2 text-sm"
            >
              <UIcon
                :name="o.icon"
                class="size-4 shrink-0 text-emerald-600 dark:text-emerald-400"
                aria-hidden="true"
              />{{ o.label }}
            </li>
          </ul>
        </li>
      </ol>

      <!-- 5 · you see how it went -->
      <div class="mt-6 flex flex-col gap-2 rounded-2xl bg-neutral-900 px-6 py-5 text-sm text-neutral-300 sm:flex-row sm:items-center sm:gap-6 dark:bg-neutral-800/80 dark:ring-1 dark:ring-white/10">
        <p class="shrink-0 font-semibold text-white">
          5 · You see how it went
        </p>
        <p class="leading-6">
          Every step traced with tokens, cost and time · an alert the moment it starts failing · tests before you change it.
        </p>
      </div>
    </div>
  </section>
</template>

<style scoped>
/* A link between two steps: down on a phone, across on a wide screen, with a dot running along it. */
.flow-link {
  position: relative;
  align-self: center;
  width: 2px;
  height: 2rem;
  background: var(--ui-border-accented);
  list-style: none;
}
.flow-dot {
  position: absolute;
  left: -3px;
  width: 8px;
  height: 8px;
  border-radius: 9999px;
  background: var(--ui-primary);
  animation: flow-down 1.8s linear infinite;
}
@media (min-width: 1024px) {
  .flow-link { width: auto; min-width: 2rem; flex: 0 1 3rem; height: 2px; }
  .flow-dot { top: -3px; left: auto; animation-name: flow-across; }
}
@keyframes flow-down { from { top: -8px; } to { top: 100%; } }
@keyframes flow-across { from { left: -8px; } to { left: 100%; } }

.flow-gate { animation: flow-glow 1.8s ease-out infinite; }
@keyframes flow-glow {
  0%, 100% { box-shadow: 0 0 0 0 rgb(245 158 11 / 0.35); }
  50% { box-shadow: 0 0 0 10px rgb(245 158 11 / 0); }
}

.flow--still .flow-dot, .flow--still .flow-gate { animation-play-state: paused; }
@media (prefers-reduced-motion: reduce) {
  .flow-dot { display: none; }
  .flow-gate { animation: none; }
}
</style>
