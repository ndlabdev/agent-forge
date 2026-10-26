<script setup lang="ts">
import type { DashboardSummary } from '~/types/dashboard'
import type { RunStatus } from '~/types/run'

/** What runs now and what runs next, in the selected space. */
defineProps<{
  running: DashboardSummary['running']
  upcoming: DashboardSummary['upcoming']
}>()

// "09:00", "tomorrow 09:00" — the next 24 hours, in your time.
function when(iso: string) {
  const at = new Date(iso)
  const time = at.toLocaleTimeString(undefined, { hour: '2-digit', minute: '2-digit' })
  return at.toDateString() === new Date().toDateString() ? time : `tomorrow ${time}`
}
</script>

<template>
  <div class="grid grid-cols-1 md:grid-cols-2 gap-4">
    <section
      class="rounded-xl border border-default p-4"
      aria-labelledby="dash-now-title"
      data-testid="dashboard-now"
    >
      <h2
        id="dash-now-title"
        class="text-sm font-semibold"
      >
        Right now
      </h2>
      <p class="text-xs text-toned mt-0.5">
        <template v-if="running.working || running.waiting">
          {{ running.working }} running<template v-if="running.waiting">
            · {{ running.waiting }} waiting for a person
          </template>
        </template>
        <template v-else>
          Nothing running.
        </template>
      </p>
      <ul
        v-if="running.runs.length"
        class="mt-3 space-y-2"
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
    </section>

    <section
      class="rounded-xl border border-default p-4"
      aria-labelledby="dash-next-title"
      data-testid="dashboard-next"
    >
      <h2
        id="dash-next-title"
        class="text-sm font-semibold"
      >
        Coming up
      </h2>
      <p
        v-if="!upcoming.length"
        class="text-xs text-toned mt-0.5"
      >
        No schedules in the next 24 hours.
      </p>
      <ul
        v-else
        class="mt-3 space-y-2"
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
    </section>
  </div>
</template>
