<script setup lang="ts">
import type { RunOut } from '~/types/run'

const props = defineProps<{
  runs: RunOut[]
}>()

const { modelLabels } = useAIModelMaps()

function getModelLabel(model: string | null) {
  if (!model) return '—'
  return modelLabels.value[model] ?? model
}

function getToolCallCount(run: RunOut): number {
  return run.steps?.reduce((sum, s) => sum + (s.tool_calls?.length ?? 0), 0) ?? 0
}

// Find best values for highlighting (single pass)
const bestMetrics = computed(() => {
  const completed = props.runs.filter((r: RunOut) => r.status === 'success')
  const first = completed[0]
  if (completed.length < 2 || !first) return null

  let fastestId = first.id
  let cheapestId = first.id
  let fewestTokensId = first.id
  let minDuration = first.duration_ms ?? Infinity
  let minCredits = first.credits_used ?? Infinity
  let minTokens = first.total_tokens ?? Infinity

  for (const r of completed.slice(1)) {
    if ((r.duration_ms ?? Infinity) < minDuration) {
      minDuration = r.duration_ms ?? Infinity
      fastestId = r.id
    }
    if ((r.credits_used ?? Infinity) < minCredits) {
      minCredits = r.credits_used ?? Infinity
      cheapestId = r.id
    }
    if ((r.total_tokens ?? Infinity) < minTokens) {
      minTokens = r.total_tokens ?? Infinity
      fewestTokensId = r.id
    }
  }

  return { fastestId, cheapestId, fewestTokensId }
})
</script>

<template>
  <div class="rounded-xl border border-default bg-default overflow-hidden">
    <div class="overflow-x-auto">
      <table class="w-full table-fixed text-sm">
        <thead>
          <tr class="border-b border-default">
            <th
              scope="col"
              class="text-left px-4 py-3 text-xs font-semibold text-toned uppercase tracking-wider w-36 shrink-0"
            >
              Metric
            </th>
            <!-- Each column: what was asked, and a link to that run (docs/RUNS_UI_PLAN.md §3.3). -->
            <th
              v-for="run in runs"
              :key="run.id"
              scope="col"
              class="text-left px-4 py-3 min-w-48 align-top font-normal"
            >
              <NuxtLink
                :to="`/runs/${run.id}`"
                class="block text-sm font-medium line-clamp-2 underline-offset-2 hover:underline"
                :title="run.task"
              >
                {{ run.task }}
              </NuxtLink>
              <RunStatusBadge
                :status="run.status"
                size="sm"
                class="mt-1.5"
              />
            </th>
          </tr>
        </thead>
        <tbody class="divide-y divide-default">
          <!-- Agent -->
          <tr>
            <td class="px-4 py-3 text-xs font-medium text-toned">
              Agent
            </td>
            <td
              v-for="run in runs"
              :key="run.id"
              class="px-4 py-3 text-xs"
            >
              <NuxtLink
                v-if="run.agent_name"
                :to="`/agents/${run.agent_id}`"
                class="inline-flex items-center gap-1 underline underline-offset-2"
              >
                <UIcon
                  name="i-lucide-bot"
                  class="size-3"
                />
                {{ run.agent_name }}
              </NuxtLink>
              <span
                v-else
                class="text-muted"
              >—</span>
            </td>
          </tr>

          <!-- Model -->
          <tr>
            <td class="px-4 py-3 text-xs font-medium text-toned">
              Model
            </td>
            <td
              v-for="run in runs"
              :key="run.id"
              class="px-4 py-3 text-xs"
            >
              <UBadge
                v-if="run.model_used"
                color="neutral"
                variant="outline"
                size="md"
              >
                {{ getModelLabel(run.model_used) }}
              </UBadge>
              <span
                v-else
                class="text-muted"
              >—</span>
            </td>
          </tr>

          <!-- Duration -->
          <tr>
            <td class="px-4 py-3 text-xs font-medium text-toned">
              Duration
            </td>
            <td
              v-for="run in runs"
              :key="run.id"
              class="px-4 py-3 text-xs"
              :class="bestMetrics?.fastestId === run.id ? 'text-green-700 dark:text-green-300 font-semibold' : ''"
            >
              {{ formatDuration(run.duration_ms) }}<span
                v-if="bestMetrics?.fastestId === run.id"
                class="font-normal"
              > · fastest</span>
            </td>
          </tr>

          <!-- Tokens -->
          <tr>
            <td class="px-4 py-3 text-xs font-medium text-toned">
              Tokens
            </td>
            <td
              v-for="run in runs"
              :key="run.id"
              class="px-4 py-3 text-xs"
              :class="bestMetrics?.fewestTokensId === run.id ? 'text-green-700 dark:text-green-300 font-semibold' : ''"
            >
              {{ run.total_tokens?.toLocaleString() ?? '—' }}<span
                v-if="bestMetrics?.fewestTokensId === run.id"
                class="font-normal"
              > · fewest</span>
            </td>
          </tr>

          <!-- Cost -->
          <tr>
            <td class="px-4 py-3 text-xs font-medium text-toned">
              Cost
            </td>
            <td
              v-for="run in runs"
              :key="run.id"
              class="px-4 py-3 text-xs"
            >
              {{ run.total_cost ? formatCost(run.total_cost) : '—' }}
            </td>
          </tr>

          <!-- Credits -->
          <tr>
            <td class="px-4 py-3 text-xs font-medium text-toned">
              Credits
            </td>
            <td
              v-for="run in runs"
              :key="run.id"
              class="px-4 py-3 text-xs"
              :class="bestMetrics?.cheapestId === run.id ? 'text-green-700 dark:text-green-300 font-semibold' : ''"
            >
              {{ run.credits_used != null ? formatCredits(run.credits_used) : '—' }}<span
                v-if="bestMetrics?.cheapestId === run.id"
                class="font-normal"
              > · cheapest</span>
            </td>
          </tr>

          <!-- Steps -->
          <tr>
            <td class="px-4 py-3 text-xs font-medium text-toned">
              Steps
            </td>
            <td
              v-for="run in runs"
              :key="run.id"
              class="px-4 py-3 text-xs"
            >
              {{ run.steps?.length ?? '—' }}
            </td>
          </tr>

          <!-- Tool Calls -->
          <tr>
            <td class="px-4 py-3 text-xs font-medium text-toned">
              Tool Calls
            </td>
            <td
              v-for="run in runs"
              :key="run.id"
              class="px-4 py-3 text-xs"
            >
              {{ getToolCallCount(run) || '—' }}
            </td>
          </tr>

          <!-- Created -->
          <tr>
            <td class="px-4 py-3 text-xs font-medium text-toned">
              Created
            </td>
            <td
              v-for="run in runs"
              :key="run.id"
              class="px-4 py-3 text-xs text-muted"
            >
              {{ formatDateTimeShort(run.created_at) }}
            </td>
          </tr>
        </tbody>
      </table>
    </div>
  </div>
</template>
