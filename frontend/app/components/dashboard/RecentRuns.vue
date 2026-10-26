<script setup lang="ts">
import type { DashboardRun } from '~/types/dashboard'
import type { RunSource } from '~/types/run'
import { RUN_SOURCE } from '~/utils/runs'

/** The latest runs as a table: status at a glance, columns that line up. */
defineProps<{ runs: DashboardRun[] }>()

const DOT: Record<string, string> = {
  success: 'bg-success', error: 'bg-error', timeout: 'bg-warning', cancelled: 'bg-(--ui-border-accented)',
  running: 'bg-info', pending: 'bg-info', waiting_approval: 'bg-warning'
}
const STATUS: Record<string, string> = {
  success: 'Succeeded', error: 'Failed', timeout: 'Timed out', cancelled: 'Cancelled',
  running: 'Running', pending: 'Queued', waiting_approval: 'Waiting for approval'
}
// A run that took far longer than usual stands out.
function slow(ms: number | null | undefined) {
  return !!ms && ms > 5 * 60_000
}
function when(iso: string) {
  const at = new Date(iso)
  return at.toDateString() === new Date().toDateString()
    ? at.toLocaleTimeString(undefined, { hour: '2-digit', minute: '2-digit' })
    : at.toLocaleString(undefined, { month: 'short', day: 'numeric', hour: '2-digit', minute: '2-digit' })
}
</script>

<template>
  <section
    class="rounded-xl border border-default bg-default overflow-hidden"
    aria-labelledby="dash-runs-title"
    data-testid="dashboard-runs"
  >
    <div class="flex items-center justify-between px-4 sm:px-5 py-3">
      <h2
        id="dash-runs-title"
        class="text-sm font-semibold"
      >
        Recent runs
      </h2>
      <NuxtLink
        to="/runs"
        class="text-xs font-medium text-primary underline-offset-2 hover:underline"
      >All runs →</NuxtLink>
    </div>
    <div class="overflow-x-auto">
      <table class="w-full text-sm">
        <thead>
          <tr class="text-left text-xs text-toned border-t border-default">
            <th class="font-medium px-4 sm:px-5 py-2">
              Task
            </th>
            <th class="font-medium px-3 py-2 hidden md:table-cell">
              Agent
            </th>
            <th class="font-medium px-3 py-2 text-right hidden sm:table-cell">
              Took
            </th>
            <th class="font-medium px-4 sm:px-5 py-2 text-right">
              When
            </th>
          </tr>
        </thead>
        <tbody>
          <tr
            v-for="run in runs"
            :key="run.id"
            class="border-t border-default hover:bg-elevated/50"
          >
            <td class="px-4 sm:px-5 py-2.5 max-w-0 w-full">
              <div class="flex items-center gap-2.5 min-w-0">
                <span
                  class="size-2 rounded-full shrink-0"
                  :class="DOT[run.status] ?? 'bg-(--ui-border-accented)'"
                  role="img"
                  :aria-label="STATUS[run.status] ?? run.status"
                />
                <NuxtLink
                  :to="`/runs/${run.id}`"
                  class="truncate hover:underline underline-offset-2"
                  :title="run.task"
                >{{ run.task }}</NuxtLink>
                <span
                  v-if="run.source && run.source !== 'manual' && RUN_SOURCE[run.source as RunSource]"
                  class="hidden lg:inline shrink-0 text-xs text-toned"
                >{{ RUN_SOURCE[run.source as RunSource].label }}</span>
              </div>
              <p class="md:hidden ps-4.5 text-xs text-toned truncate">
                {{ run.agent_name }}
              </p>
            </td>
            <td class="px-3 py-2.5 text-toned whitespace-nowrap hidden md:table-cell">
              <NuxtLink
                :to="`/agents/${run.agent_id}`"
                class="hover:underline underline-offset-2"
              >{{ run.agent_name }}</NuxtLink>
            </td>
            <td
              class="px-3 py-2.5 text-right tabular-nums whitespace-nowrap hidden sm:table-cell"
              :class="slow(run.duration_ms) ? 'text-warning font-medium' : 'text-toned'"
            >
              {{ formatDuration(run.duration_ms ?? null) }}
            </td>
            <td class="px-4 sm:px-5 py-2.5 text-right text-toned tabular-nums whitespace-nowrap">
              {{ when(run.created_at) }}
            </td>
          </tr>
        </tbody>
      </table>
    </div>
  </section>
</template>
