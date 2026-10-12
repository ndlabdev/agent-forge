<script setup lang="ts">
import type { WorkflowRunEvent } from '~/types/workflow'

defineProps<{ events: WorkflowRunEvent[] }>()

function eventIcon(event: string): string {
  switch (event) {
    case 'status_change': return 'i-lucide-activity'
    case 'step_start': return 'i-lucide-play'
    case 'step_done': return 'i-lucide-check-circle'
    case 'approval_needed': return 'i-lucide-user-check'
    case 'done': return 'i-lucide-flag'
    default: return 'i-lucide-circle'
  }
}

function eventColor(event: WorkflowRunEvent): string {
  if (event.event === 'done') {
    return event.data.status === 'success'
      ? 'text-green-500'
      : 'text-red-500'
  }
  if (event.event === 'step_done') {
    if (event.data.status === 'condition') return 'text-amber-500'
    return event.data.status === 'success' || event.data.status === 'approved'
      ? 'text-green-500'
      : 'text-red-500'
  }
  if (event.event === 'approval_needed') return 'text-orange-500'
  if (event.event === 'step_start') return 'text-blue-500'
  return 'text-muted'
}

function eventLabel(event: WorkflowRunEvent): string {
  switch (event.event) {
    case 'status_change': return `Status: ${event.data.status}`
    case 'step_start': return `Step ${event.data.step} started`
    case 'step_done': return `Step ${event.data.step} ${event.data.status}`
    case 'approval_needed': return `Step ${event.data.step} is waiting for your approval`
    case 'done': return `Workflow ${event.data.status}`
    default: return event.event
  }
}
</script>

<template>
  <div class="space-y-2">
    <div
      v-for="(ev, idx) in events"
      :key="idx"
      class="flex items-start gap-2"
    >
      <UIcon
        :name="eventIcon(ev.event)"
        class="w-4 h-4 shrink-0 mt-0.5"
        :class="eventColor(ev)"
      />
      <div class="flex-1 min-w-0">
        <p class="text-sm font-medium">
          {{ eventLabel(ev) }}
        </p>
        <p
          v-if="ev.data.task"
          class="text-xs text-muted mt-0.5 line-clamp-2"
        >
          {{ ev.data.task }}
        </p>
        <p
          v-if="ev.data.result && ev.event === 'done'"
          class="text-xs text-muted mt-0.5 line-clamp-3"
        >
          {{ ev.data.result }}
        </p>
      </div>
    </div>
  </div>
</template>
