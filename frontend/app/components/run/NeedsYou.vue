<script setup lang="ts">
import { useRunAttentionQuery } from '~/queries/useRuns'

// What needs you, above the runs (docs/RUNS_UI_PLAN.md §8): runs waiting for
// your approval, schedules that keep failing. Nothing to show: nothing shown.
const { data } = useRunAttentionQuery()
const items = computed(() => {
  const a = data.value
  if (!a) return []
  const waiting = a.waiting.map(w => ({
    key: `w-${w.run_id}`,
    icon: 'i-lucide-hand',
    text: `${w.agent_name} is waiting for your approval`,
    detail: w.task,
    when: `since ${formatTimeAgo(w.since)}`,
    to: `/runs/${w.run_id}`,
    action: 'Review'
  }))
  const more = a.waiting_total - a.waiting.length
  const failing = a.failing_schedules.map(s => ({
    key: `s-${s.schedule_id}`,
    icon: 'i-lucide-calendar-x',
    text: `${s.agent_name} · “${s.title}” has failed ${s.failures} times in a row`,
    detail: s.error ?? '',
    when: s.next_run_at ? `next run ${formatTimeAgo(s.next_run_at)}` : '',
    to: `/agents/${s.agent_id}#schedules`,
    action: 'Open schedule'
  }))
  return [...waiting, ...(more > 0 ? [{ key: 'more', icon: 'i-lucide-hand', text: `${more} more waiting for you`, detail: '', when: '', to: '/approvals', action: 'See all' }] : []), ...failing]
})
</script>

<template>
  <section
    v-if="items.length"
    class="rounded-xl border border-warning/40 bg-warning/5 p-4"
    aria-labelledby="needs-you-title"
    data-testid="runs-needs-you"
  >
    <h2
      id="needs-you-title"
      class="text-sm font-semibold"
    >
      Needs you
    </h2>
    <ul class="mt-2 divide-y divide-warning/20">
      <li
        v-for="item in items"
        :key="item.key"
        class="flex flex-col gap-1 py-2 sm:flex-row sm:items-center sm:gap-3"
      >
        <UIcon
          :name="item.icon"
          class="hidden size-4 shrink-0 text-warning sm:block"
          aria-hidden="true"
        />
        <div class="min-w-0 flex-1 text-sm">
          <p class="font-medium">
            {{ item.text }}
          </p>
          <p
            v-if="item.detail || item.when"
            class="truncate text-xs text-toned"
          >
            {{ item.detail }}<template v-if="item.detail && item.when">
              ·
            </template>{{ item.when }}
          </p>
        </div>
        <UButton
          :to="item.to"
          size="sm"
          color="neutral"
          variant="outline"
          class="self-start sm:self-auto"
        >
          {{ item.action }}
        </UButton>
      </li>
    </ul>
  </section>
</template>
