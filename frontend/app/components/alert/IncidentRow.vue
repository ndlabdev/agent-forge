<script setup lang="ts">
import type { AlertIncidentOut } from '~/types/alert'
import { lasted, shortDate } from '~/utils/alerts'

/** An incident in the history: when, what (at its worst, the API's line),
 * how long it lasted. One made from the alerts sent before incidents keeps their words. */
const props = defineProps<{ incident: AlertIncidentOut }>()

const inc = computed(() => props.incident)
const when = computed(() => {
  const start = new Date(inc.value.started_at)
  const time = start.toLocaleTimeString('en-US', { hour: 'numeric', minute: '2-digit' })
  return `${shortDate(inc.value.started_at)}, ${time}`
})
const after = computed(() => {
  if (!inc.value.ended_at) return 'still on'
  const told = inc.value.reminders ? ` · told ${inc.value.reminders + 1} times` : ''
  return `lasted ${lasted(inc.value)}${told}`
})
</script>

<template>
  <li
    class="grid gap-x-4 gap-y-1 px-4 py-3 sm:grid-cols-[9.5rem_minmax(0,1fr)_auto] items-baseline"
    data-testid="alert-incident-row"
  >
    <span class="text-sm text-toned tabular-nums">{{ when }}</span>
    <span class="min-w-0 wrap-anywhere">
      <b class="font-semibold">{{ inc.headline }}</b>
      <span class="text-sm text-toned"> — {{ after }}</span>
      <span
        v-if="inc.migrated"
        class="block text-xs text-toned"
      >Sent before alerts became incidents, as it was worded then.</span>
    </span>
    <UBadge
      :color="inc.ended_at ? 'success' : 'error'"
      variant="outline"
      class="justify-self-start"
    >
      {{ inc.ended_at ? 'Ended' : 'Open' }}
    </UBadge>
  </li>
</template>
