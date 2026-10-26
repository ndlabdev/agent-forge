<script setup lang="ts">
import type { ReportData } from '~/types/analytics'

/** The period in four figures (docs/ANALYTICS_PLAN.md, direction A): runs,
 * failures (of finished runs), credits (by the ledger), time worked. Each
 * compared with the period before, when that means something. */
const props = defineProps<{ kpis: ReportData['kpis'], days: number, failedTo: string }>()

function versus(now: number, before: number) {
  const span = `the ${props.days} days before`
  if (!before) return now ? `0 in ${span}` : ''
  const d = now - before
  return d === 0 ? `same as ${span}` : `${d > 0 ? '+' : '−'}${formatNumber(Math.abs(d))} vs ${span}`
}
const share = computed(() => props.kpis.failure_rate === null ? null : Math.round(100 * props.kpis.failure_rate))
const failedTone = computed(() => {
  const d = props.kpis.failed - props.kpis.previous.failed
  return !props.kpis.previous.failed || d === 0 ? 'text-toned' : d > 0 ? 'text-error' : 'text-success'
})
const cost = computed(() => props.kpis.provider_cost ? formatCost(props.kpis.provider_cost) : '$0')
</script>

<template>
  <section
    class="rounded-xl border border-default bg-default grid grid-cols-2 lg:grid-cols-4"
    aria-label="The period in four figures"
    data-testid="analytics-kpis"
  >
    <div class="px-4 sm:px-5 py-4 min-w-0">
      <p class="text-xs text-toned">
        Runs
      </p>
      <p class="text-3xl font-bold tabular-nums leading-tight">
        {{ formatNumber(kpis.runs) }}
      </p>
      <p class="text-xs font-medium text-success">
        {{ formatNumber(kpis.succeeded) }} succeeded
      </p>
      <p class="text-xs text-toned">
        {{ versus(kpis.runs, kpis.previous.runs) }}<template v-if="kpis.eval_runs">
          <template v-if="versus(kpis.runs, kpis.previous.runs)">
            ·
          </template>+{{ kpis.eval_runs }} eval run{{ kpis.eval_runs === 1 ? '' : 's' }}
        </template>
      </p>
    </div>

    <div class="px-4 sm:px-5 py-4 min-w-0 border-l border-default">
      <p class="text-xs text-toned">
        Failed
      </p>
      <p
        class="text-3xl font-bold tabular-nums leading-tight"
        :class="kpis.failed ? 'text-error' : ''"
      >
        {{ formatNumber(kpis.failed) }}
      </p>
      <div
        class="mt-1.5 h-1.5 rounded-full bg-elevated"
        role="img"
        :aria-label="share === null ? 'No finished runs' : `${share}% of finished runs failed`"
      >
        <div
          class="h-1.5 rounded-full bg-error"
          :style="{ width: `${share ?? 0}%` }"
        />
      </div>
      <p class="mt-1 text-xs text-toned">
        <template v-if="share === null">
          None finished
        </template>
        <template v-else>
          {{ share }}% of finished runs<template v-if="kpis.failed">
            ·
            <NuxtLink
              :to="failedTo"
              class="underline underline-offset-2"
            >see them</NuxtLink>
          </template>
        </template>
      </p>
      <p
        v-if="versus(kpis.failed, kpis.previous.failed)"
        class="text-xs"
        :class="failedTone"
      >
        {{ versus(kpis.failed, kpis.previous.failed) }}
      </p>
    </div>

    <div class="px-4 sm:px-5 py-4 min-w-0 border-t lg:border-t-0 lg:border-l border-default">
      <p class="text-xs text-toned">
        Credits spent{{ kpis.credits_scope === 'runs' ? ' on these runs' : '' }}
      </p>
      <p class="text-3xl font-bold tabular-nums leading-tight">
        {{ formatNumber(kpis.credits) }}
      </p>
      <p class="text-xs text-toned">
        {{ kpis.credits_scope === 'runs' ? 'their charges' : 'runs, evals, images, optimizations' }}
      </p>
      <p class="text-xs text-toned">
        AI providers charged {{ cost }}<template v-if="versus(kpis.credits, kpis.previous.credits)">
          · {{ versus(kpis.credits, kpis.previous.credits) }}
        </template>
      </p>
    </div>

    <div class="px-4 sm:px-5 py-4 min-w-0 border-t border-l lg:border-t-0 border-default">
      <p class="text-xs text-toned">
        Typical time
      </p>
      <p class="text-3xl font-bold tabular-nums leading-tight">
        {{ formatDuration(kpis.median_ms) }}
      </p>
      <p
        v-if="kpis.p95_ms"
        class="text-xs text-toned"
      >
        95% within {{ formatDuration(kpis.p95_ms) }}
      </p>
      <p class="text-xs text-toned">
        working — not waiting for approval
      </p>
    </div>
  </section>
</template>
