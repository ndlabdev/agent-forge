<script setup lang="ts">
import type { RunEvent } from '~/types/run'

const { modelLabels } = useAIModelMaps()

defineProps<{ events: RunEvent[] }>()

function iconFor(event: RunEvent['event']): string {
  switch (event) {
    case 'status_change': return 'i-lucide-activity'
    case 'step_start': return 'i-lucide-cpu'
    case 'tool_call': return 'i-lucide-wrench'
    case 'tool_result': return 'i-lucide-check-circle-2'
    case 'approval_needed': return 'i-lucide-shield-alert'
    case 'research_progress': return 'i-lucide-telescope'
    case 'done': return 'i-lucide-flag'
    default: return 'i-lucide-dot'
  }
}

function colorFor(ev: RunEvent): string {
  switch (ev.event) {
    case 'status_change': return 'bg-blue-500'
    case 'step_start': return 'bg-indigo-500'
    case 'tool_call': return 'bg-amber-500'
    case 'tool_result': return ev.data.ok ? 'bg-green-500' : 'bg-red-500'
    case 'approval_needed': return 'bg-orange-500'
    case 'research_progress': return 'bg-teal-500'
    case 'done': return ev.data.status === 'success' ? 'bg-green-500' : 'bg-red-500'
    default: return 'bg-gray-400'
  }
}

function iconColorFor(ev: RunEvent): string {
  switch (ev.event) {
    case 'status_change': return 'text-blue-500'
    case 'step_start': return 'text-indigo-500'
    case 'tool_call': return 'text-amber-500'
    case 'tool_result': return ev.data.ok ? 'text-green-500' : 'text-red-500'
    case 'approval_needed': return 'text-orange-500'
    case 'research_progress': return 'text-teal-500'
    case 'done': return ev.data.status === 'success' ? 'text-green-500' : 'text-red-500'
    default: return 'text-muted'
  }
}

function labelFor(ev: RunEvent): string {
  switch (ev.event) {
    case 'status_change': return `Status → ${ev.data.status}`
    case 'step_start': return `Step ${ev.data.step}`
    case 'tool_call': return `Calling ${ev.data.tool}`
    case 'tool_result': return `${ev.data.tool} → ${ev.data.ok ? 'OK' : 'Failed'}`
    case 'approval_needed': return ev.data.tool === 'pipeline_approval'
      ? `Step ${ev.data.step} is waiting for your approval`
      : `Waiting approval: ${ev.data.tool}`
    case 'research_progress': return String(ev.data.message ?? 'Researching')
    case 'done': return `Done — ${ev.data.status}`
    default: return ev.event
  }
}

function subtitleFor(ev: RunEvent): string | null {
  if (ev.event === 'step_start' && ev.data.model) {
    return modelLabels.value[ev.data.model as string] ?? (ev.data.model as string)
  }
  if (ev.event === 'research_progress') {
    return RESEARCH_PHASE_LABELS[ev.data.phase as string] ?? null
  }
  return null
}
</script>

<template>
  <ol class="relative">
    <TransitionGroup name="timeline">
      <li
        v-for="(ev, idx) in events"
        :key="idx"
        class="relative pl-7 pb-4 last:pb-0"
      >
        <!-- Vertical line -->
        <span
          v-if="idx < events.length - 1"
          class="absolute left-2.25 top-5 bottom-0 w-px bg-gray-200 dark:bg-gray-700"
        />

        <!-- Dot -->
        <span
          class="absolute left-0 top-1 flex items-center justify-center w-4.75 h-4.75 rounded-full bg-white dark:bg-gray-900 ring-2 ring-gray-200 dark:ring-gray-700"
        >
          <span
            class="w-2 h-2 rounded-full"
            :class="colorFor(ev)"
          />
        </span>

        <!-- Content -->
        <div class="flex items-center gap-2 min-h-4.75">
          <UIcon
            :name="iconFor(ev.event)"
            class="w-3.5 h-3.5 shrink-0"
            :class="iconColorFor(ev)"
          />
          <span
            class="text-sm"
            :class="ev.event === 'done' ? 'font-semibold' : 'text-muted'"
          >
            {{ labelFor(ev) }}
          </span>
          <span
            v-if="subtitleFor(ev)"
            class="text-xs text-muted"
          >
            · {{ subtitleFor(ev) }}
          </span>
        </div>
      </li>
    </TransitionGroup>
  </ol>
</template>

<style scoped>
.timeline-enter-active {
  transition: all 0.3s ease-out;
}
.timeline-enter-from {
  opacity: 0;
  transform: translateY(-8px);
}
</style>
