<script setup lang="ts">
import { useAgentQualityQuery } from '~/queries/useAgents'
import { useSuiteFromRatedMutation } from '~/queries/useEvals'
import type { AgentQuality } from '~/types/agent'
import { getErrorMessage } from '~/utils/error'

// The agent's Overview › Quality (docs/features/evals.md §8, sketch C): is it
// giving good answers — in its tests, version by version, and when people use
// it, month by month (finished, failed, rated up and down).
const props = defineProps<{ agentId: string, evalsOn: boolean }>()
const emit = defineEmits<{ openTab: [tab: string] }>()
const toast = useToast()

const { data, isLoading, isError, error } = useAgentQualityQuery(() => props.agentId)
const q = computed<AgentQuality | undefined>(() => data.value?.data)
const fromRated = useSuiteFromRatedMutation(() => props.agentId)

const pct = (a: number, b: number) => (b ? Math.round((100 * a) / b) : 0)

// Months from its first run to now (at most 12), empty ones included.
const MONTH = new Intl.DateTimeFormat(undefined, { month: 'short' })
const DAY = new Intl.DateTimeFormat(undefined, { day: 'numeric', month: 'short' })
const months = computed(() => {
  const rows = q.value?.months ?? []
  if (!rows.length) return []
  const byKey = new Map(rows.map(r => [r.month, r]))
  const [y0, m0] = rows[0]!.month.split('-').map(Number) as [number, number]
  const now = new Date()
  const out = []
  let y = y0
  let m = m0
  while ((y < now.getFullYear() || (y === now.getFullYear() && m <= now.getMonth() + 1)) && out.length < 24) {
    const key = `${y}-${String(m).padStart(2, '0')}`
    const r = byKey.get(key)
    const saved = (q.value?.versions_saved ?? []).filter(v => v.at.slice(0, 7) === key)
    out.push({
      key, label: MONTH.format(new Date(y, m - 1, 1)),
      runs: r?.runs ?? 0, finished: r?.finished ?? 0, failed: r?.failed ?? 0,
      up: r?.rated_up ?? 0, down: r?.rated_down ?? 0,
      saved: saved.map(v => `v${v.version} saved · ${DAY.format(new Date(v.at))}`)
    })
    if (m === 12) {
      y++
      m = 1
    } else {
      m++
    }
  }
  return out.slice(-12)
})
const peak = computed(() => Math.max(1, ...months.value.map(m => m.runs)))
const BAR_PX = 140
const barTitle = (m: (typeof months.value)[number]) =>
  `${m.label}: ${m.runs} run${m.runs === 1 ? '' : 's'} — ${m.finished} finished, ${m.failed} failed; rated ${m.up} up, ${m.down} down`

const rated = computed(() => (q.value ? q.value.totals.rated_up + q.value.totals.rated_down : 0))

async function makeTests() {
  try {
    const res = await fromRated.mutateAsync()
    toast.add({ title: `Made “${res.data.name}” — ${res.data.cases.length} cases`, description: 'Run it from Evals.', color: 'success' })
    emit('openTab', 'evals')
  } catch (err: unknown) {
    toast.add({ title: 'Couldn\'t make the tests', description: getErrorMessage(err), color: 'error' })
  }
}
</script>

<template>
  <section
    class="space-y-4"
    aria-labelledby="quality-title"
    data-testid="agent-quality"
  >
    <div>
      <h3
        id="quality-title"
        class="text-sm font-semibold"
      >
        Quality
      </h3>
      <p class="text-xs text-toned">
        Is it giving good answers — in its tests, and when people use it.
      </p>
    </div>
    <USkeleton
      v-if="isLoading"
      class="h-40 rounded-xl"
    />
    <UAlert
      v-else-if="isError"
      color="error"
      variant="subtle"
      title="Couldn't load its quality"
      :description="getErrorMessage(error, '')"
    />
    <template v-else-if="q">
      <div class="grid grid-cols-1 gap-3 sm:grid-cols-3">
        <!-- Tests -->
        <div
          class="space-y-1.5 rounded-xl border p-3"
          :class="q.tests.length ? 'border-default' : 'border-dashed border-accented'"
          data-testid="quality-tests"
        >
          <p class="text-xs text-toned">
            Tests
          </p>
          <template v-if="q.tests.length">
            <p
              v-for="t in q.tests.slice(0, 3)"
              :key="t.suite_id"
              class="text-sm"
            >
              <b class="tabular-nums">{{ t.versions.at(-1)!.passed }} of {{ t.versions.at(-1)!.total }} right</b>
              <span class="text-toned"> · v{{ t.versions.at(-1)!.version ?? '?' }} · {{ t.name }}</span>
            </p>
            <UButton
              variant="link"
              size="xs"
              class="p-0"
              label="See the results"
              @click="emit('openTab', 'evals')"
            />
          </template>
          <template v-else-if="q.suites_not_run.length">
            <p class="text-lg font-semibold">
              Not run yet
            </p>
            <p class="text-xs text-toned">
              {{ q.suites_not_run.length === 1 ? `“${q.suites_not_run[0]}” is ready` : `${q.suites_not_run.length} suites are ready` }} — run it to see how many it gets right.
            </p>
            <UButton
              size="sm"
              label="Run it in Evals"
              @click="emit('openTab', 'evals')"
            />
          </template>
          <template v-else>
            <p class="text-lg font-semibold">
              None yet
            </p>
            <p class="text-xs text-toned">
              Without tests, a change to its instructions can make answers worse and nothing tells you.
            </p>
            <UButton
              v-if="evalsOn && q.good_answers"
              size="sm"
              :loading="fromRated.isPending.value"
              :label="`Make tests from its ${q.good_answers} good answer${q.good_answers === 1 ? '' : 's'}`"
              data-testid="quality-make-tests"
              @click="makeTests"
            />
            <UButton
              v-else-if="evalsOn"
              variant="link"
              size="xs"
              class="p-0"
              label="Add test cases"
              @click="emit('openTab', 'evals')"
            />
          </template>
        </div>
        <!-- Finished -->
        <div class="space-y-1 rounded-xl border border-default p-3">
          <p class="text-xs text-toned">
            Finished · all time
          </p>
          <p class="text-lg font-semibold tabular-nums">
            {{ q.totals.finished }} of {{ q.totals.runs }}
          </p>
          <p
            v-if="q.totals.runs"
            class="text-xs"
            :class="q.totals.failed ? 'text-error' : 'text-toned'"
          >
            {{ pct(q.totals.finished, q.totals.runs) }}% · {{ q.totals.failed }} failed
          </p>
        </div>
        <!-- Rated -->
        <div class="space-y-1 rounded-xl border border-default p-3">
          <p class="text-xs text-toned">
            Rated by people · all time
          </p>
          <p class="text-lg font-semibold tabular-nums">
            {{ q.totals.rated_up }} up · {{ q.totals.rated_down }} down
          </p>
          <p class="text-xs text-toned">
            {{ rated }} of {{ q.totals.runs }} answers rated ({{ pct(rated, q.totals.runs) }}%)
          </p>
        </div>
      </div>

      <!-- Runs by month -->
      <div
        v-if="months.length"
        class="space-y-3 rounded-xl border border-default p-4"
        data-testid="quality-months"
      >
        <div class="flex flex-wrap items-baseline justify-between gap-2">
          <h4 class="text-sm font-semibold">
            Runs by month
          </h4>
          <div class="flex gap-4 text-xs text-toned">
            <span class="flex items-center gap-1.5"><span class="size-2.5 rounded-sm bg-blue-500" />Finished</span>
            <span class="flex items-center gap-1.5"><span class="size-2.5 rounded-sm bg-red-700" />Failed</span>
          </div>
        </div>
        <div class="overflow-x-auto">
          <div
            class="grid min-w-[30rem] items-end gap-x-2"
            :style="{ gridTemplateColumns: `repeat(${months.length}, minmax(0, 1fr))` }"
          >
            <div
              v-for="m in months"
              :key="m.key"
              class="flex flex-col justify-end"
              :class="m.saved.length ? 'border-l-2 border-dashed border-violet-500 pl-1' : ''"
              :style="{ height: `${BAR_PX + 40}px` }"
              :title="barTitle(m)"
            >
              <span
                v-for="s in m.saved"
                :key="s"
                class="mb-auto whitespace-nowrap text-[11px] font-semibold leading-4 text-violet-700 dark:text-violet-300"
              >{{ s }}</span>
              <span
                v-if="m.runs"
                class="text-center text-xs tabular-nums text-toned"
              >{{ m.runs }}</span>
              <div
                v-if="m.failed"
                class="rounded-t bg-red-700"
                :style="{ height: `${Math.max(3, (m.failed / peak) * BAR_PX)}px` }"
              />
              <div
                v-if="m.runs - m.failed"
                class="bg-blue-500"
                :class="m.failed ? 'mt-0.5' : 'rounded-t'"
                :style="{ height: `${Math.max(3, ((m.runs - m.failed) / peak) * BAR_PX)}px` }"
              />
              <div
                v-if="!m.runs"
                class="h-px bg-accented"
              />
            </div>
            <span
              v-for="m in months"
              :key="`l-${m.key}`"
              class="pt-1 text-center text-xs text-toned"
            >{{ m.label }}</span>
            <span
              v-for="m in months"
              :key="`r-${m.key}`"
              class="border-t border-default pt-1 text-center text-[11px] leading-4 text-toned"
            ><template v-if="m.up || m.down">{{ m.up }} up<template v-if="m.down"> · <b class="text-red-700 dark:text-red-300">{{ m.down }} down</b></template></template><template v-else>—</template></span>
          </div>
        </div>
        <table class="sr-only">
          <caption>Runs by month</caption>
          <thead><tr><th>Month</th><th>Runs</th><th>Finished</th><th>Failed</th><th>Rated up</th><th>Rated down</th></tr></thead>
          <tbody>
            <tr
              v-for="m in months"
              :key="`t-${m.key}`"
            >
              <td>{{ m.key }}</td><td>{{ m.runs }}</td><td>{{ m.finished }}</td><td>{{ m.failed }}</td><td>{{ m.up }}</td><td>{{ m.down }}</td>
            </tr>
          </tbody>
        </table>
      </div>

      <div
        v-if="q.rated_down.length || q.tests.some(t => t.versions.length > 1)"
        class="grid gap-3 lg:grid-cols-2"
      >
        <!-- Answers rated down -->
        <div
          v-if="q.rated_down.length"
          class="space-y-2 rounded-xl border border-default p-4"
          data-testid="quality-rated-down"
        >
          <h4 class="text-sm font-semibold">
            Answers rated down · {{ q.totals.rated_down }}
          </h4>
          <ul class="divide-y divide-default text-sm">
            <li
              v-for="r in q.rated_down"
              :key="r.run_id"
              class="flex justify-between gap-3 py-2"
            >
              <NuxtLink
                :to="`/runs/${r.run_id}`"
                class="min-w-0 truncate hover:underline"
              >{{ r.task || 'Untitled run' }}</NuxtLink>
              <span class="shrink-0 text-xs text-toned">{{ formatTimeAgo(r.at) }}</span>
            </li>
          </ul>
          <UButton
            v-if="evalsOn"
            size="sm"
            color="neutral"
            variant="outline"
            label="Improve the instructions from them"
            @click="emit('openTab', 'optimize')"
          />
        </div>
        <!-- Tests by version -->
        <div
          v-if="q.tests.some(t => t.versions.length > 1)"
          class="space-y-3 rounded-xl border border-default p-4"
          data-testid="quality-versions"
        >
          <h4 class="text-sm font-semibold">
            Tests, version by version
          </h4>
          <div
            v-for="t in q.tests.filter(x => x.versions.length > 1)"
            :key="t.suite_id"
            class="space-y-1.5"
          >
            <p class="text-xs text-toned">
              {{ t.name }}
            </p>
            <ol class="flex flex-wrap items-center gap-1.5 text-sm">
              <li
                v-for="(v, i) in t.versions"
                :key="v.eval_run_id"
                class="flex items-center gap-1.5"
              >
                <span
                  class="rounded-lg border px-2 py-1 tabular-nums"
                  :class="i > 0 && v.passed < t.versions[i - 1]!.passed ? 'border-red-300 bg-red-50 dark:border-red-800 dark:bg-red-950/30' : 'border-default'"
                >v{{ v.version ?? '?' }} · {{ v.passed }}/{{ v.total }}</span>
                <UIcon
                  v-if="i < t.versions.length - 1"
                  name="i-lucide-arrow-right"
                  class="size-3.5 text-toned"
                  aria-hidden="true"
                />
              </li>
            </ol>
          </div>
        </div>
      </div>
    </template>
  </section>
</template>
