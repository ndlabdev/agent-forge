<script setup lang="ts">
import type { ActivityAttention, ActivityKind, ActivitySummary } from '~/types/activity'
import type { RunReason } from '~/types/analytics'
import { ACTIVITY_KINDS } from '~/utils/activity'
import { RUN_REASON } from '~/utils/runs'
import { cronToLabel } from '~/utils/cron'

/** The period at a glance (docs/ACTIVITY_PLAN.md §10, direction B): how
 * much changed, of which kind (each a filter), by whom, its runs, and what
 * needs a look now. */
const props = defineProps<{
  summary: ActivitySummary
  days: number
  kind?: ActivityKind
  person?: string
  runs: number
  failed: number
  runsTo: string
  failedTo: string
  /** The Runs page for one agent's failed runs since a day. */
  failingTo: (agentId: string, since: string) => string
}>()
const emit = defineEmits<{ kind: [ActivityKind | undefined], person: [string | undefined] }>()

const kinds = computed(() => ACTIVITY_KINDS
  .filter(k => k.value in props.summary.by_kind)
  .map(k => ({ ...k, n: props.summary.by_kind[k.value] ?? 0 })))
const top = computed(() => Math.max(1, ...kinds.value.map(k => k.n)))
const none = computed(() => kinds.value.filter(k => !k.n).map(k => k.label.toLowerCase()))

const looks = computed(() => {
  const out: { key: string, name: string, to: string, text: string }[] = []
  const paused = new Map<string, Extract<ActivityAttention, { kind: 'schedule_paused' }>[]>()
  for (const a of props.summary.attention) {
    switch (a.kind) {
      case 'failing_agent': {
        const since = new Date(a.since).toLocaleDateString(undefined, { month: 'short', day: 'numeric' })
        const why = a.reason ? RUN_REASON[a.reason as RunReason]?.label : undefined
        out.push({ key: `run-${a.agent_id}`, name: a.name, to: props.failingTo(a.agent_id, a.since), text: `${a.runs} runs in a row failed since ${since}${why ? ` — ${why}` : ''}` })
        break
      }
      case 'documents_failed':
        out.push({ key: `kb-${a.kb_id}`, name: a.name, to: `/knowledge-bases/${a.kb_id}`, text: `${a.count} document${a.count === 1 ? '' : 's'} couldn't be loaded` })
        break
      case 'schedule_paused':
        paused.set(a.agent_id, [...(paused.get(a.agent_id) ?? []), a])
        break
      case 'callback_paused':
        out.push({ key: `hook-${a.webhook_id}`, name: a.agent, to: `/agents/${a.agent_id}#webhooks`, text: 'webhook callback paused after failed deliveries' })
    }
  }
  for (const [agentId, ss] of paused) {
    const why = ss.every(s => s.why === 'failures') ? 'after failed runs' : 'by Heedpilot'
    const what = ss.length === 1 ? `schedule ${ss[0]!.name || cronToLabel(ss[0]!.cron)}` : `${ss.length} schedules`
    out.push({ key: `sched-${agentId}`, name: ss[0]!.agent, to: `/agents/${agentId}#schedules`, text: `${what} paused ${why}` })
  }
  return out
})
</script>

<template>
  <aside
    class="space-y-4"
    aria-label="The period at a glance"
    data-testid="activity-summary"
  >
    <section
      v-if="looks.length"
      class="rounded-xl border border-error/30 bg-error/5 p-4 space-y-2"
      aria-labelledby="needs-a-look"
      data-testid="activity-attention"
    >
      <h2
        id="needs-a-look"
        class="text-sm font-semibold text-error flex items-center gap-1.5"
      >
        <UIcon
          name="i-lucide-triangle-alert"
          class="size-4"
        />
        Needs a look
      </h2>
      <ul class="space-y-2 text-sm">
        <li
          v-for="a in looks"
          :key="a.key"
        >
          <NuxtLink
            :to="a.to"
            class="font-semibold text-highlighted underline decoration-default underline-offset-4 hover:decoration-current"
          >{{ a.name }}</NuxtLink>
          <span class="text-toned"> — {{ a.text }}</span>
        </li>
      </ul>
    </section>

    <section class="rounded-xl border border-default p-4 space-y-3">
      <div>
        <p class="text-3xl font-bold tabular-nums leading-none">
          {{ formatNumber(summary.changes) }}
        </p>
        <p class="mt-1 text-sm text-toned">
          change{{ summary.changes === 1 ? '' : 's' }} to {{ summary.things }} thing{{ summary.things === 1 ? '' : 's' }} · {{ days }} days
        </p>
      </div>
      <div
        role="group"
        aria-label="Kind of change"
        class="space-y-0.5"
      >
        <button
          type="button"
          class="w-full flex items-center justify-between rounded-lg px-2.5 py-1.5 text-sm text-start transition-colors"
          :class="!kind ? 'bg-elevated font-semibold text-highlighted' : 'hover:bg-elevated/60'"
          :aria-pressed="!kind"
          @click="emit('kind', undefined)"
        >
          Everything <span class="tabular-nums">{{ formatNumber(summary.changes) }}</span>
        </button>
        <template
          v-for="k in kinds"
          :key="k.value"
        >
          <button
            v-if="k.n || kind === k.value"
            type="button"
            class="w-full rounded-lg px-2.5 py-1.5 text-sm text-start transition-colors"
            :class="kind === k.value ? 'bg-elevated font-semibold text-highlighted' : 'hover:bg-elevated/60'"
            :aria-pressed="kind === k.value"
            @click="emit('kind', kind === k.value ? undefined : k.value)"
          >
            <span class="flex items-center justify-between gap-2">
              <span class="flex items-center gap-2 min-w-0">
                <UIcon
                  :name="k.icon"
                  class="size-4 shrink-0 text-toned"
                />
                <span class="truncate">{{ k.label }}</span>
              </span>
              <span class="tabular-nums">{{ formatNumber(k.n) }}</span>
            </span>
            <span
              class="mt-1 block h-1 rounded-full bg-elevated"
              aria-hidden="true"
            >
              <span
                class="block h-1 rounded-full bg-primary/70"
                :style="{ width: `${Math.max(2, Math.round(100 * k.n / top))}%` }"
              />
            </span>
          </button>
        </template>
        <p
          v-if="none.length"
          class="px-2.5 pt-1 text-xs text-toned"
        >
          No changes to {{ none.join(', ') }}
        </p>
      </div>
    </section>

    <section
      v-if="summary.people?.length"
      class="rounded-xl border border-default p-4 space-y-2"
      aria-labelledby="who"
    >
      <h2
        id="who"
        class="text-sm font-semibold"
      >
        Who
      </h2>
      <div
        role="group"
        aria-labelledby="who"
        class="space-y-0.5"
      >
        <button
          v-for="p in summary.people"
          :key="p.id"
          type="button"
          class="w-full flex items-center justify-between gap-2 rounded-lg px-2.5 py-1.5 text-sm text-start"
          :class="person === p.id ? 'bg-elevated font-semibold text-highlighted' : 'hover:bg-elevated/60'"
          :aria-pressed="person === p.id"
          @click="emit('person', person === p.id ? undefined : p.id)"
        >
          <span class="flex items-center gap-2 min-w-0">
            <UAvatar
              :alt="p.name ?? 'Someone'"
              size="2xs"
              :ui="{ fallback: 'text-highlighted' }"
            />
            <span class="truncate">{{ p.name ?? 'Someone' }}</span>
          </span>
          <span class="tabular-nums text-toned">{{ p.changes }}</span>
        </button>
      </div>
    </section>

    <section class="hidden lg:block rounded-xl border border-default p-4">
      <p class="text-sm text-toned">
        Runs
      </p>
      <p class="mt-0.5 text-xl font-bold tabular-nums">
        <NuxtLink
          v-if="runs"
          :to="runsTo"
          class="hover:underline underline-offset-4"
        >{{ formatNumber(runs) }}</NuxtLink>
        <template v-else>
          0
        </template>
        <template v-if="failed">
          <span class="text-sm font-semibold text-toned"> · </span>
          <NuxtLink
            :to="failedTo"
            class="text-sm font-semibold text-error underline decoration-error/40 underline-offset-4"
          >{{ formatNumber(failed) }} failed</NuxtLink>
        </template>
      </p>
      <NuxtLink
        to="/analytics"
        class="mt-1 inline-block text-xs text-toned underline underline-offset-4"
      >More in Analytics</NuxtLink>
    </section>
  </aside>
</template>
