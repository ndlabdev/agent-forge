<script setup lang="ts">
import type { DashboardSummary } from '~/types/dashboard'

/** The first steps for a new account (docs/DASHBOARD_PLAN.md Q5): each ticks
 * itself off from what exists; hidden once all are done, or when you hide it
 * (in this browser — a convenience, not a setting). */
const props = defineProps<{ steps: DashboardSummary['getting_started'], userId: string }>()

const STEPS = [
  { key: 'agent', title: 'Make an agent', hint: 'Start from a tested one in the Gallery, or from scratch.', to: '/gallery', action: 'Gallery' },
  { key: 'run', title: 'Give it a task', hint: 'Run it once and see how it answers.', to: '/agents', action: 'Your agents' },
  { key: 'knowledge', title: 'Give it your documents', hint: 'A knowledge base it reads, and cites, before answering.', to: '/knowledge-bases', action: 'Knowledge bases' },
  { key: 'automation', title: 'Put it to work', hint: 'On a schedule, from another app\'s webhook, or as a chat on your website.', to: '/agents', action: 'Your agents' }
] as const

const storageKey = computed(() => `dashboard:getting-started-hidden:${props.userId}`)
const hidden = ref(false)
onMounted(() => {
  try {
    hidden.value = localStorage.getItem(storageKey.value) === '1'
  } catch { /* storage blocked: shown */ }
})
function hide() {
  hidden.value = true
  try {
    localStorage.setItem(storageKey.value, '1')
  } catch { /* storage blocked: hidden until reload */ }
}

const done = computed(() => STEPS.filter(s => props.steps[s.key]).length)
const next = computed(() => STEPS.find(s => !props.steps[s.key])?.key)
</script>

<template>
  <section
    v-if="!hidden && done < STEPS.length"
    class="rounded-xl border border-default p-4 sm:p-5"
    aria-labelledby="dash-start-title"
    data-testid="dashboard-getting-started"
  >
    <div class="flex flex-wrap items-start justify-between gap-2">
      <div>
        <h2
          id="dash-start-title"
          class="text-sm font-semibold"
        >
          Get started
        </h2>
        <p class="text-xs text-toned mt-0.5">
          {{ done }} of {{ STEPS.length }} done
        </p>
      </div>
      <UButton
        size="xs"
        color="neutral"
        variant="ghost"
        label="Hide"
        @click="hide"
      />
    </div>
    <ol class="mt-3 grid grid-cols-1 md:grid-cols-2 gap-3">
      <li
        v-for="(s, i) in STEPS"
        :key="s.key"
        class="flex items-start gap-3 rounded-lg border border-default p-3"
        :class="steps[s.key] ? '' : (next === s.key ? 'ring-1 ring-primary/40' : '')"
        :data-done="steps[s.key]"
      >
        <UIcon
          :name="steps[s.key] ? 'i-lucide-circle-check' : 'i-lucide-circle'"
          class="size-5 shrink-0 mt-0.5"
          :class="steps[s.key] ? 'text-success' : 'text-toned'"
        />
        <div class="flex-1 min-w-0">
          <p
            class="text-sm font-medium"
            :class="steps[s.key] ? 'line-through text-toned' : ''"
          >
            {{ i + 1 }}. {{ s.title }}<span class="sr-only">{{ steps[s.key] ? ' — done' : '' }}</span>
          </p>
          <p class="text-xs text-toned">
            {{ s.hint }}
          </p>
        </div>
        <UButton
          v-if="!steps[s.key]"
          size="xs"
          :variant="next === s.key ? 'solid' : 'outline'"
          :color="next === s.key ? 'primary' : 'neutral'"
          :label="s.action"
          :to="s.to"
          class="shrink-0"
        />
      </li>
    </ol>
  </section>
</template>
