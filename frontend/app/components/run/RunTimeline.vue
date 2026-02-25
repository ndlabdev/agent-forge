<script setup lang="ts">
import type { RunEvent } from '~/types/events'

defineProps<{ events: RunEvent[] }>()

function iconFor(event: RunEvent['event']): string {
  switch (event) {
    case 'status_change': return 'i-lucide-activity'
    case 'step_start': return 'i-lucide-cpu'
    case 'tool_call': return 'i-lucide-wrench'
    case 'tool_result': return 'i-lucide-check-circle-2'
    case 'done': return 'i-lucide-flag'
    default: return 'i-lucide-dot'
  }
}

function labelFor(ev: RunEvent): string {
  switch (ev.event) {
    case 'status_change': return `Status → ${ev.data.status}`
    case 'step_start': return `Step ${ev.data.step} — ${ev.data.model}`
    case 'tool_call': return `Calling ${ev.data.tool}`
    case 'tool_result': return `${ev.data.tool} → ${ev.data.ok ? 'OK' : 'Failed'}`
    case 'done': return `Done — ${ev.data.status}`
    default: return ev.event
  }
}
</script>

<template>
  <ol class="space-y-2">
    <li v-for="(ev, idx) in events" :key="idx" class="flex items-start gap-2.5 text-sm">
      <UIcon
        :name="iconFor(ev.event)"
        class="w-4 h-4 mt-0.5 shrink-0"
        :class="{
          'text-primary': ev.event === 'done',
          'text-green-500': ev.event === 'tool_result' && ev.data.ok,
          'text-red-500': ev.event === 'tool_result' && !ev.data.ok,
          'text-muted': !['done', 'tool_result'].includes(ev.event)
        }"
      />
      <span :class="ev.event === 'done' ? 'font-medium' : 'text-muted'">
        {{ labelFor(ev) }}
      </span>
    </li>
  </ol>
</template>
