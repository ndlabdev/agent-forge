<script setup lang="ts">
import type { BrowserStep, RunEvent } from '~/types/run'

// The Browser Agent's latest screenshot while a run is going.
const props = defineProps<{ runId: string, events: RunEvent[] }>()

const last = computed<BrowserStep | null>(() => {
  for (let i = props.events.length - 1; i >= 0; i--) {
    const e = props.events[i]
    if (e?.event === 'browser') return e.data as unknown as BrowserStep
  }
  return null
})
</script>

<template>
  <div
    v-if="last"
    class="space-y-1"
  >
    <RunBrowserShot
      v-if="last.screenshot"
      :run-id="runId"
      :file="last.screenshot"
      :alt="last.title"
    />
    <p class="truncate text-[11px] text-muted">
      <UIcon
        name="i-lucide-app-window"
        class="inline size-3 -mt-0.5"
      />
      {{ last.n }}. {{ last.action }} — {{ last.url }}
    </p>
  </div>
</template>
