<script setup lang="ts">
import type { DashboardSummary } from '~/types/dashboard'
import type { RunStatus } from '~/types/run'

/** What runs now and next — one line when there's nothing. */
const props = defineProps<{
  running: DashboardSummary['running']
  upcoming: DashboardSummary['upcoming']
}>()
const quiet = computed(() => !props.running.runs.length && !props.upcoming.length)

// "09:00", "tomorrow 09:00" — the next 24 hours, in your time.
function when(iso: string) {
  const at = new Date(iso)
  const time = at.toLocaleTimeString(undefined, { hour: '2-digit', minute: '2-digit' })
  return at.toDateString() === new Date().toDateString() ? time : `tomorrow ${time}`
}
</script>

<template>
  <section
    class="rounded-xl border border-default bg-default px-4 sm:px-5 py-3"
    aria-labelledby="dash-now-title"
    data-testid="dashboard-now"
  >
    <h2
      id="dash-now-title"
      class="text-sm font-semibold"
    >
      Now &amp; next
    </h2>
    <p
      v-if="quiet"
      class="mt-1 text-sm text-toned"
    >
      Nothing running · no schedules in the next 24 h
    </p>
    <template v-else>
      <p
        v-if="running.working || running.waiting"
        class="mt-1 text-xs text-toned"
      >
        {{ running.working }} running<template v-if="running.waiting">
          · {{ running.waiting }} waiting for a person
        </template>
      </p>
      <ul
        v-if="running.runs.length"
        class="mt-2 space-y-1.5"
      >
        <li
          v-for="r in running.runs"
          :key="r.id"
          class="flex items-center gap-2 text-sm min-w-0"
        >
          <RunStatusBadge
            :status="r.status as RunStatus"
            class="shrink-0"
          />
          <NuxtLink
            :to="`/runs/${r.id}`"
            class="truncate underline-offset-2 hover:underline min-w-0"
          >{{ r.agent_name }}: {{ r.task }}</NuxtLink>
        </li>
      </ul>
      <p
        v-if="upcoming.length"
        class="mt-3 text-xs font-medium text-toned"
      >
        Coming up
      </p>
      <p
        v-else
        class="mt-2 text-xs text-toned"
      >
        No schedules in the next 24 h
      </p>
      <ul
        v-if="upcoming.length"
        class="mt-1 space-y-1.5"
        data-testid="dashboard-next"
      >
        <li
          v-for="u in upcoming"
          :key="u.id"
          class="flex items-baseline gap-2 text-sm min-w-0"
        >
          <span class="text-toned tabular-nums shrink-0">{{ when(u.next_run_at) }}</span>
          <NuxtLink
            :to="`/agents/${u.agent_id}#schedules`"
            class="truncate underline-offset-2 hover:underline min-w-0"
          >{{ u.agent_name }}: {{ u.task }}</NuxtLink>
        </li>
      </ul>
    </template>
  </section>
</template>
