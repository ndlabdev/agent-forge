<script setup lang="ts">
import { useCreditActivityQuery } from '~/queries/useBilling'
import { formatDay } from '~/utils/formatters'

/** Credit activity a day at a time (docs/BILLING_PLAN.md S5): the day's
 * spending as one line — a failed run given back costs nothing — and every
 * credit added on its own line. */
defineProps<{ scope: 'everyone' | 'yours' }>()

const q = useCreditActivityQuery()
const days = computed(() => q.data.value?.pages.flatMap(p => p.data?.days ?? []) ?? [])
const ADDED: Record<string, string> = { topup: 'Bought', subscription: 'Plan credits', adjustment: 'Adjusted by Heedpilot' }

function dayLabel(day: string): string {
  const named = new Date(`${day}T12:00:00`).toLocaleDateString('en-US', { weekday: 'short', month: 'short', day: 'numeric' })
  const today = new Date()
  const iso = (d: Date) => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`
  if (day === iso(today)) return `Today · ${named}`
  if (day === iso(new Date(today.getTime() - 86_400_000))) return `Yesterday · ${named}`
  return named
}
</script>

<template>
  <section
    aria-labelledby="activity-title"
    class="space-y-3"
    data-testid="billing-activity"
  >
    <h3
      id="activity-title"
      class="text-base font-semibold text-highlighted"
    >
      Credit activity
      <span
        v-if="scope === 'yours'"
        class="text-sm font-normal text-toned"
      >· your charges in it, and what was added</span>
    </h3>
    <div
      v-if="q.isLoading.value"
      class="space-y-2"
    >
      <USkeleton
        v-for="i in 3"
        :key="i"
        class="h-14 rounded-xl"
      />
    </div>
    <p
      v-else-if="!days.length"
      class="text-sm text-toned"
    >
      Nothing yet.
    </p>
    <template v-else>
      <div
        v-for="d in days"
        :key="d.day"
        class="space-y-1.5"
      >
        <h4
          class="text-xs font-semibold uppercase tracking-wide text-toned"
          :title="formatDay(d.day)"
        >
          {{ dayLabel(d.day) }}
        </h4>
        <ul class="rounded-xl border border-default divide-y divide-default">
          <li
            v-for="a in d.added"
            :key="a.id"
            class="flex flex-wrap items-center gap-x-3 gap-y-0.5 px-4 py-3 text-sm"
          >
            <span class="font-medium text-highlighted">{{ ADDED[a.type] ?? a.type }}</span>
            <span class="text-toned truncate min-w-0 flex-1">{{ a.description }}</span>
            <span
              class="tabular-nums font-semibold"
              :class="a.amount >= 0 ? 'text-success' : 'text-highlighted'"
            >{{ a.amount >= 0 ? '+' : '−' }}{{ Math.abs(a.amount).toLocaleString() }}</span>
          </li>
          <li
            v-if="d.charges || d.given_back"
            class="flex flex-wrap items-center gap-x-3 gap-y-0.5 px-4 py-3 text-sm"
          >
            <span class="font-medium text-highlighted">{{ d.charges.toLocaleString() }} charge{{ d.charges === 1 ? '' : 's' }}</span>
            <span class="text-toned flex-1 min-w-0">
              <template v-if="d.given_back">{{ d.given_back }} failed and given back</template>
            </span>
            <span class="tabular-nums font-semibold text-highlighted">−{{ d.spent.toLocaleString() }}</span>
          </li>
          <li
            v-if="d.balance_after != null"
            class="px-4 py-2 text-xs text-toned text-right tabular-nums"
          >
            {{ d.balance_after.toLocaleString() }} at the end of the day
          </li>
        </ul>
      </div>
      <UButton
        v-if="q.hasNextPage.value"
        color="neutral"
        variant="outline"
        size="sm"
        label="Show older"
        :loading="q.isFetchingNextPage.value"
        @click="q.fetchNextPage()"
      />
    </template>
  </section>
</template>
