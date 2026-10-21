<script setup lang="ts">
import type { PromptUsage } from '~/types/prompt'

/** Who uses a prompt and how it runs, by version (docs/PROMPT_LIBRARY_PLAN.md §8.3 Usage). */
const props = defineProps<{ usage: PromptUsage, liveVersion: number }>()

// Runs per day for the last 30 days, split by version (a stacked bar per day).
const days = computed(() => {
  const out: { day: string, label: string, parts: { version: number | null, runs: number }[], total: number }[] = []
  const today = new Date()
  for (let i = 29; i >= 0; i--) {
    const d = new Date(Date.UTC(today.getUTCFullYear(), today.getUTCMonth(), today.getUTCDate() - i))
    const day = d.toISOString().slice(0, 10)
    const parts = props.usage.daily.filter(x => x.day === day).map(x => ({ version: x.version, runs: x.runs }))
    out.push({ day, label: d.toLocaleDateString(undefined, { month: 'short', day: 'numeric' }), parts, total: parts.reduce((s, p) => s + p.runs, 0) })
  }
  return out
})
const peak = computed(() => Math.max(1, ...days.value.map(d => d.total)))
const versions = computed(() => [...new Set(props.usage.by_version.map(v => v.version))])
// Colours by version, newest first; text labels carry the meaning too.
const SHADES = ['bg-violet-600', 'bg-sky-500', 'bg-amber-500', 'bg-emerald-500', 'bg-rose-400', 'bg-slate-400']
function shade(version: number | null) {
  const i = versions.value.indexOf(version)
  return SHADES[Math.min(i < 0 ? SHADES.length - 1 : i, SHADES.length - 1)]
}
const totalRuns = computed(() => props.usage.by_version.reduce((s, v) => s + v.runs, 0))
</script>

<template>
  <div class="space-y-5">
    <section class="rounded-2xl border border-default bg-default overflow-hidden">
      <h3 class="px-4 py-3 text-sm font-semibold border-b border-default">
        Agents using it
      </h3>
      <p
        v-if="!usage.agents.length && !usage.others"
        class="px-4 py-6 text-sm text-toned text-center"
      >
        No agent uses this prompt yet. Link it from an agent's Configuration tab.
      </p>
      <div
        v-else
        class="overflow-x-auto"
      >
        <table class="w-full text-sm">
          <thead class="text-left text-xs text-toned">
            <tr>
              <th
                scope="col"
                class="px-4 py-2 font-medium"
              >
                Agent
              </th>
              <th
                scope="col"
                class="px-4 py-2 font-medium"
              >
                Version
              </th>
              <th
                scope="col"
                class="px-4 py-2 font-medium text-right"
              >
                Runs (30 days)
              </th>
              <th
                scope="col"
                class="px-4 py-2 font-medium text-right"
              >
                Failed
              </th>
            </tr>
          </thead>
          <tbody class="divide-y divide-default">
            <tr
              v-for="a in usage.agents"
              :key="a.id"
            >
              <td class="px-4 py-2.5">
                <NuxtLink
                  :to="`/agents/${a.id}`"
                  class="font-medium hover:underline"
                >{{ a.name }}</NuxtLink>
              </td>
              <td class="px-4 py-2.5 text-toned">
                {{ a.pinned_version ? `Pinned to v${a.pinned_version}` : `Follows live (v${liveVersion})` }}
              </td>
              <td class="px-4 py-2.5 text-right tabular-nums">
                {{ a.runs_30d.toLocaleString() }}
              </td>
              <td
                class="px-4 py-2.5 text-right tabular-nums"
                :class="a.errors_30d ? 'text-error font-medium' : 'text-toned'"
              >
                {{ a.errors_30d.toLocaleString() }}
              </td>
            </tr>
          </tbody>
        </table>
      </div>
      <p
        v-if="usage.others"
        class="px-4 py-2.5 text-xs text-toned border-t border-default"
      >
        + {{ usage.others }} more agent{{ usage.others > 1 ? 's' : '' }} you don't have access to.
      </p>
    </section>

    <section class="rounded-2xl border border-default bg-default p-4 space-y-4">
      <div class="flex flex-wrap items-baseline justify-between gap-2">
        <h3 class="text-sm font-semibold">
          Runs in the last 30 days
        </h3>
        <span class="text-sm text-toned">{{ totalRuns.toLocaleString() }} in all</span>
      </div>
      <p
        v-if="!totalRuns"
        class="text-sm text-toned"
      >
        No runs yet.
      </p>
      <template v-else>
        <ul class="flex flex-wrap gap-x-4 gap-y-1.5 text-sm">
          <li
            v-for="v in usage.by_version"
            :key="String(v.version)"
            class="inline-flex items-center gap-1.5"
          >
            <span
              class="size-2.5 rounded-sm"
              :class="shade(v.version)"
              aria-hidden="true"
            />
            <span class="font-medium">v{{ v.version ?? '?' }}</span>
            <span class="text-toned">{{ v.runs.toLocaleString() }} run{{ v.runs === 1 ? '' : 's' }}<template v-if="v.errors">, {{ v.errors }} failed</template></span>
          </li>
        </ul>
        <!-- Runs per day; each day's bar is split by version. -->
        <div
          class="flex items-end gap-0.5 h-24"
          role="img"
          :aria-label="`Runs per day over the last 30 days; the busiest day had ${peak}.`"
        >
          <div
            v-for="d in days"
            :key="d.day"
            class="flex-1 flex flex-col-reverse min-w-0 rounded-t-sm overflow-hidden bg-elevated/40"
            :style="{ height: `${Math.max(2, (d.total / peak) * 100)}%` }"
            :title="`${d.label}: ${d.total} run${d.total === 1 ? '' : 's'}`"
          >
            <div
              v-for="p in d.parts"
              :key="String(p.version)"
              :class="shade(p.version)"
              :style="{ height: `${(p.runs / Math.max(1, d.total)) * 100}%` }"
            />
          </div>
        </div>
      </template>
    </section>
  </div>
</template>
