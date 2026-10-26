<script setup lang="ts">
import type { ActivityDay, ActivityFilter, ActivityKind } from '~/types/activity'
import type { ActivityGroup } from '~/utils/activity'
import { useActivityQuery } from '~/queries/useActivity'
import { ACTIVITY_KINDS, groupActivity, localDay } from '~/utils/activity'
import { getErrorMessage } from '~/utils/error'

definePageMeta({ middleware: 'auth' })

// docs/ACTIVITY_PLAN.md §10 (direction B): the period at a glance beside a
// timeline of the viewer's days — one line per person, kind and day; days
// that changed nothing in a row as one line. Filters live in the URL.
const route = useRoute()
const router = useRouter()

const PERIODS = [7, 30, 90] as const
const KIND_VALUES = ACTIVITY_KINDS.map(k => k.value) as string[]
const one = (v: unknown) => (typeof v === 'string' && v ? v.slice(0, 64) : undefined)

const filter = computed<ActivityFilter>(() => {
  const q = route.query
  const period = Number(q.period)
  return {
    period: (PERIODS as readonly number[]).includes(period) ? period as 7 | 30 | 90 : 30,
    ...(typeof q.kind === 'string' && KIND_VALUES.includes(q.kind) ? { kind: q.kind as ActivityKind } : {}),
    ...(one(q.agent) ? { agent: one(q.agent) } : {}),
    ...(one(q.person) ? { person: one(q.person) } : {})
  }
})
function setFilter(next: Partial<Record<'period' | 'kind' | 'agent' | 'person', string | undefined>>) {
  const q: Record<string, string> = {}
  for (const [k, v] of Object.entries({ ...route.query, ...next })) {
    if (typeof v === 'string' && v) q[k] = v
  }
  if (q.period === '30') delete q.period
  router.replace({ query: q })
}

const { data, isLoading, isError, error, refetch, hasNextPage, isFetchingNextPage, fetchNextPage } = useActivityQuery(filter)
const first = computed(() => data.value?.pages[0]?.data)
const space = computed(() => first.value?.space)
const inOrg = computed(() => !!space.value?.org_id)
const items = computed(() => data.value?.pages.flatMap(p => p.data.items) ?? [])
const hasFilters = computed(() => !!(filter.value.kind || filter.value.agent || filter.value.person))
const clear = () => setFilter({ kind: undefined, agent: undefined, person: undefined })

// ── Runs, by the viewer's days (the Runs page's from / to / days=local) ──
function runsTo(from: string, to: string, extra: Record<string, string> = {}) {
  const q: Record<string, string> = { from, to, days: 'local', ...extra }
  if (filter.value.agent) q.agent = filter.value.agent
  return router.resolve({ path: '/runs', query: q }).fullPath
}
const runDays = computed(() => first.value?.days ?? [])
const totals = computed(() => runDays.value.reduce((t, d) => ({ runs: t.runs + d.runs, failed: t.failed + d.failed }), { runs: 0, failed: 0 }))
const failingTo = (agentId: string, since: string) => router.resolve({
  path: '/runs', query: { agent: agentId, status: 'failed', from: localDay(since), to: first.value?.window.end ?? localDay(since), days: 'local' }
}).fullPath

// ── The timeline: days that changed something, and quiet stretches ──
type Entry
  = | { type: 'day', date: string, groups: ActivityGroup[], runs?: ActivityDay }
    | { type: 'quiet', from: string, to: string, runs: number, failed: number }
const entries = computed<Entry[]>(() => {
  const groups = groupActivity(items.value)
  const byDay = new Map<string, ActivityGroup[]>()
  for (const g of groups) byDay.set(g.day, [...(byDay.get(g.day) ?? []), g])
  const runs = new Map(runDays.value.map(d => [d.date, d]))
  // With more to load, only down to the oldest change shown (its day may go on).
  const oldest = items.value.at(-1)
  const floor = hasNextPage.value && oldest ? localDay(oldest.created_at) : ''
  const dates = [...new Set([...byDay.keys(), ...[...runs.keys()].filter(d => d >= floor)])].sort().reverse()
  const out: Entry[] = []
  for (const date of dates) {
    const gs = byDay.get(date)
    const r = runs.get(date)
    if (gs?.length) {
      out.push({ type: 'day', date, groups: gs, runs: r })
      continue
    }
    const prev = out.at(-1)
    if (prev?.type === 'quiet') {
      prev.from = date
      prev.runs += r?.runs ?? 0
      prev.failed += r?.failed ?? 0
    } else {
      out.push({ type: 'quiet', from: date, to: date, runs: r?.runs ?? 0, failed: r?.failed ?? 0 })
    }
  }
  // Quiet up to now: say so to today.
  const top = out[0]
  const end = first.value?.window.end
  if (top?.type === 'quiet' && end && top.to < end) top.to = end
  return out
})

const subtitle = computed(() => (space.value?.org_id
  ? `What changed in ${space.value.org_name ?? 'the organization'}`
  : 'What changed in your own space'))
</script>

<template>
  <UDashboardPanel id="activity">
    <template #header>
      <UDashboardNavbar>
        <template #leading>
          <UDashboardSidebarCollapse />
        </template>
        <template #title>
          <div class="min-w-0">
            <h1 class="text-lg font-semibold leading-tight">
              Activity
            </h1>
            <p class="text-xs text-toned truncate">
              {{ subtitle }}
            </p>
          </div>
        </template>
        <template #right>
          <SpaceSwitch
            v-if="space"
            :org-id="space.org_id"
            class="hidden md:flex"
            @switched="setFilter({ agent: undefined, person: undefined })"
          />
        </template>
      </UDashboardNavbar>
    </template>

    <template #body>
      <div class="primary-aa max-w-6xl w-full mx-auto space-y-5">
        <SpaceSwitch
          v-if="space"
          :org-id="space.org_id"
          class="md:hidden w-full max-w-none"
          @switched="setFilter({ agent: undefined, person: undefined })"
        />
        <div
          class="flex flex-wrap items-center gap-2"
          data-testid="activity-filters"
        >
          <div
            role="group"
            aria-label="Period"
            class="flex items-center gap-0.5 rounded-lg bg-elevated p-0.5"
          >
            <UButton
              v-for="p in PERIODS"
              :key="p"
              size="xs"
              color="neutral"
              :label="`${p} days`"
              :variant="filter.period === p ? 'solid' : 'ghost'"
              :aria-pressed="filter.period === p"
              @click="setFilter({ period: String(p) })"
            />
          </div>
          <AgentSelectMenu
            :model-value="filter.agent ?? ''"
            :space="space ? (space.org_id ?? 'personal') : undefined"
            placeholder="All agents"
            class="w-52"
            aria-label="Agent"
            @update:model-value="setFilter({ agent: $event || undefined })"
          />
          <UButton
            v-if="hasFilters"
            size="xs"
            color="neutral"
            variant="link"
            icon="i-lucide-x"
            label="Clear filters"
            @click="clear"
          />
        </div>

        <div
          v-if="isLoading"
          class="grid gap-8 lg:grid-cols-[18rem_minmax(0,1fr)]"
          aria-busy="true"
        >
          <USkeleton class="h-72 rounded-xl" />
          <div class="space-y-4">
            <USkeleton
              v-for="i in 5"
              :key="i"
              class="h-12 rounded-lg"
            />
          </div>
        </div>

        <UAlert
          v-else-if="isError || !first"
          color="error"
          variant="subtle"
          icon="i-lucide-circle-x"
          title="Couldn't load the activity"
          :description="getErrorMessage(error, '')"
          :actions="[{ label: 'Try again', color: 'neutral', variant: 'outline', onClick: () => { refetch() } }]"
        />

        <div
          v-else
          class="grid gap-8 lg:grid-cols-[18rem_minmax(0,1fr)] items-start"
        >
          <ActivitySummary
            v-if="first.summary"
            class="lg:sticky lg:top-4"
            :summary="first.summary"
            :days="filter.period"
            :kind="filter.kind"
            :person="filter.person"
            :runs="totals.runs"
            :failed="totals.failed"
            :runs-to="runsTo(first.window.start, first.window.end)"
            :failed-to="runsTo(first.window.start, first.window.end, { status: 'failed' })"
            :failing-to="failingTo"
            @kind="setFilter({ kind: $event })"
            @person="setFilter({ person: $event })"
          />

          <div
            class="min-w-0 max-w-3xl space-y-6"
            data-testid="activity-days"
          >
            <UEmpty
              v-if="!entries.length"
              icon="i-lucide-history"
              :title="hasFilters ? 'Nothing matches these filters' : `Nothing happened in the last ${filter.period} days`"
              :description="hasFilters ? undefined : (inOrg
                ? 'When someone in the organization makes or changes an agent, a knowledge base, a tool, a schedule or a key, it shows here.'
                : 'When you make or change an agent, a knowledge base, a tool, a schedule or a key, it shows here — with each day\'s runs.')"
              :actions="hasFilters
                ? [{ label: 'Clear filters', color: 'neutral' as const, variant: 'outline' as const, onClick: clear }]
                : filter.period < 90 ? [{ label: 'Show 90 days', color: 'neutral' as const, variant: 'outline' as const, onClick: () => setFilter({ period: '90' }) }] : []"
            />
            <template
              v-for="e in entries"
              :key="e.type === 'day' ? e.date : `q-${e.to}`"
            >
              <ActivityDay
                v-if="e.type === 'day'"
                :date="e.date"
                :runs="e.runs"
                :groups="e.groups"
                :in-org="inOrg"
                :runs-to="runsTo(e.date, e.date)"
                :failed-to="runsTo(e.date, e.date, { status: 'failed' })"
              />
              <ActivityQuiet
                v-else
                :from="e.from"
                :to="e.to"
                :runs="e.runs"
                :failed="e.failed"
                :runs-to="runsTo(e.from, e.to)"
                :failed-to="runsTo(e.from, e.to, { status: 'failed' })"
              />
            </template>
            <div
              v-if="entries.length"
              class="flex justify-center pt-2"
            >
              <UButton
                v-if="hasNextPage"
                color="neutral"
                variant="outline"
                icon="i-lucide-chevrons-down"
                label="Earlier changes"
                :loading="isFetchingNextPage"
                @click="fetchNextPage()"
              />
              <p
                v-else
                class="text-sm text-toned"
              >
                That's everything in the last {{ filter.period }} days<template v-if="filter.period < 90">
                  ·
                  <button
                    type="button"
                    class="underline underline-offset-4"
                    @click="setFilter({ period: '90' })"
                  >
                    show 90 days
                  </button>
                </template>
              </p>
            </div>
          </div>
        </div>
      </div>
    </template>
  </UDashboardPanel>
</template>
