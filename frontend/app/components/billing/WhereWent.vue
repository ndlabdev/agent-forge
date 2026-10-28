<script setup lang="ts">
import type { BillingSummary } from '~/types/billing'

/** Where the last 30 days' credits went, by agent (docs/BILLING_PLAN.md S4). */
const props = defineProps<{ summary: BillingSummary }>()

const rows = computed(() => {
  const s = props.summary.spending
  const out = s.by_agent.map(a => ({ key: a.agent_id, label: a.name ?? 'A deleted agent', to: a.name ? `/agents/${a.agent_id}` : undefined, credits: a.credits, muted: false }))
  if (s.other_agents) out.push({ key: 'other', label: 'Other agents', to: undefined, credits: s.other_agents, muted: true })
  if (s.without_agent) out.push({ key: 'none', label: 'Evals, optimizations, images in chat', to: undefined, credits: s.without_agent, muted: true })
  return out
})
const top = computed(() => Math.max(1, ...rows.value.map(r => r.credits)))
const more = computed(() => props.summary.space === 'org'
  ? { to: '/settings/organization-usage', label: 'By person and agent' }
  : { to: '/analytics', label: 'Open in Analytics' })
</script>

<template>
  <section
    aria-labelledby="went-title"
    class="rounded-xl border border-default bg-default p-5 sm:p-6 space-y-4"
    data-testid="billing-went"
  >
    <div class="flex flex-wrap items-baseline gap-x-3 gap-y-1">
      <h3
        id="went-title"
        class="text-base font-semibold text-highlighted"
      >
        Where credits went
      </h3>
      <span class="text-sm text-toned">
        last 30 days · {{ summary.spending.last_30_days.toLocaleString() }}{{ summary.spending_scope === 'yours' ? ' · yours in it' : '' }}
      </span>
      <UButton
        :to="more.to"
        variant="link"
        size="sm"
        trailing-icon="i-lucide-arrow-right"
        :label="more.label"
        class="ms-auto px-0"
      />
    </div>
    <p
      v-if="!rows.length"
      class="text-sm text-toned"
    >
      Nothing spent in the last 30 days.
    </p>
    <ul
      v-else
      class="space-y-2.5"
    >
      <li
        v-for="r in rows"
        :key="r.key"
        class="grid grid-cols-[minmax(0,14rem)_1fr_3.5rem] items-center gap-3 text-sm"
      >
        <NuxtLink
          v-if="r.to"
          :to="r.to"
          class="truncate hover:underline"
        >{{ r.label }}</NuxtLink>
        <span
          v-else
          class="truncate text-toned"
        >{{ r.label }}</span>
        <span
          class="h-2.5 rounded-full"
          :class="r.muted ? 'bg-(--ui-text-dimmed)' : 'bg-primary'"
          :style="{ width: `${Math.max(2, (r.credits / top) * 100)}%` }"
          aria-hidden="true"
        />
        <span class="text-right tabular-nums font-semibold">{{ r.credits.toLocaleString() }}</span>
      </li>
    </ul>
  </section>
</template>
