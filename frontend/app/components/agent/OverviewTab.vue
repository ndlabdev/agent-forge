<script setup lang="ts">
import type { AgentOut, AgentOverview } from '~/types/agent'
import { getErrorMessage } from '~/utils/error'

/** An agent at a glance, for its managers (docs/AGENTS_UI_PLAN.md Q1): what it
 * has, how it's been doing, and a way into each part. */
const props = defineProps<{
  agent: AgentOut
  overview: AgentOverview | null
  loading?: boolean
  error?: unknown
}>()
const emit = defineEmits<{ openTab: [tab: string] }>()

const { modelLabels } = useAIModelMaps()
const o = computed(() => props.overview)
const failedShare = computed(() => o.value?.runs_7d.total ? Math.round(100 * o.value.runs_7d.failed / o.value.runs_7d.total) : 0)

type Row = { label: string, value: string, tab?: string, warn?: boolean }
const has = computed<Row[]>(() => {
  const x = o.value
  if (!x) return []
  const lib = x.instructions.from_library
  const rows: Row[] = []
  if (x.steps) {
    rows.push({ label: 'Steps', value: `${x.steps} agents, one after another`, tab: 'steps' })
  } else {
    rows.push({
      label: 'Instructions',
      value: lib ? (lib.missing ? 'Its Prompt Library prompt was deleted' : `From the Library: ${lib.name}`) : 'Written here',
      tab: 'config', warn: !!lib?.missing
    })
    rows.push({ label: 'Model', value: modelLabels.value[x.model_preference] ?? x.model_preference, tab: 'config' })
    rows.push({ label: 'Tools', value: x.tools ? `${x.tools}` : 'None', tab: 'config' })
    rows.push({ label: 'Knowledge', value: x.knowledge_bases ? `${x.knowledge_bases} knowledge base${x.knowledge_bases === 1 ? '' : 's'}` : 'None', tab: 'knowledge' })
  }
  rows.push({
    label: 'Schedules',
    value: x.schedules.active || x.schedules.paused
      ? `${x.schedules.active} on${x.schedules.paused ? ` · ${x.schedules.paused} paused` : ''}`
      : 'None',
    tab: 'schedules', warn: x.schedules.paused > 0
  })
  rows.push({ label: 'Webhooks', value: x.webhooks ? `${x.webhooks} trigger URL${x.webhooks === 1 ? '' : 's'} on` : 'Off', tab: 'webhooks' })
  rows.push({ label: 'Website widget', value: x.widget_on ? 'On' : 'Off', tab: 'widget' })
  if (props.agent.org_id) rows.push({ label: 'Shared with', value: x.members ? `${x.members} ${x.members === 1 ? 'person' : 'people'}` : 'No one yet', tab: 'team' })
  if (x.published) rows.push({ label: 'Gallery', value: 'Published' })
  if (x.step_of.length) rows.push({ label: 'A step of', value: x.step_of.map(a => a.name).join(', ') })
  return rows
})
</script>

<template>
  <div
    class="space-y-5"
    data-testid="agent-overview"
  >
    <USkeleton
      v-if="loading"
      class="h-48 rounded-xl"
    />
    <UAlert
      v-else-if="error"
      color="error"
      variant="subtle"
      title="Couldn't load the overview"
      :description="getErrorMessage(error, '')"
    />
    <template v-else-if="o">
      <!-- How it's doing -->
      <div class="grid grid-cols-1 sm:grid-cols-3 gap-3">
        <div class="rounded-xl border border-default p-3">
          <p class="text-xs text-toned">
            Runs, last 7 days
          </p>
          <p class="text-lg font-semibold tabular-nums">
            {{ o.runs_7d.total }}
          </p>
          <p
            v-if="o.runs_7d.failed"
            class="text-xs text-error"
          >
            {{ o.runs_7d.failed }} failed ({{ failedShare }}%)
          </p>
        </div>
        <div class="rounded-xl border border-default p-3">
          <p class="text-xs text-toned">
            Last run
          </p>
          <p class="text-lg font-semibold">
            {{ o.last_run_at ? formatTimeAgo(o.last_run_at) : 'Not run yet' }}
          </p>
          <NuxtLink
            :to="{ path: '/runs', query: { agent: agent.id } }"
            class="text-xs underline underline-offset-2"
          >All its runs</NuxtLink>
        </div>
        <div class="rounded-xl border border-default p-3">
          <p class="text-xs text-toned">
            Latest eval
          </p>
          <template v-if="o.last_eval">
            <p class="text-lg font-semibold tabular-nums">
              {{ o.last_eval.passed }}/{{ o.last_eval.total }} passed
            </p>
            <p class="text-xs text-toned truncate">
              {{ o.last_eval.suite }} · {{ formatTimeAgo(o.last_eval.at) }}
            </p>
          </template>
          <template v-else>
            <p class="text-lg font-semibold">
              None yet
            </p>
            <UButton
              variant="link"
              size="xs"
              class="p-0"
              label="Add test cases"
              @click="emit('openTab', 'evals')"
            />
          </template>
        </div>
      </div>

      <!-- Recent errors -->
      <section
        v-if="o.recent_errors.length"
        class="space-y-2"
      >
        <h3 class="text-sm font-semibold">
          Recent errors
        </h3>
        <ul class="divide-y divide-default rounded-xl border border-default">
          <li
            v-for="e in o.recent_errors"
            :key="e.run_id"
            class="p-3 text-sm flex flex-wrap gap-x-3 gap-y-1"
          >
            <NuxtLink
              :to="`/runs/${e.run_id}`"
              class="underline underline-offset-2 text-toned shrink-0"
            >{{ formatTimeAgo(e.at) }}</NuxtLink>
            <span class="text-error wrap-break-word min-w-0">{{ e.message || 'Failed' }}</span>
          </li>
        </ul>
      </section>

      <!-- What it has -->
      <section class="space-y-2">
        <h3 class="text-sm font-semibold">
          What it has
        </h3>
        <dl class="grid grid-cols-1 sm:grid-cols-[10rem_minmax(0,1fr)] gap-x-6 gap-y-2 text-sm rounded-xl border border-default p-4">
          <template
            v-for="row in has"
            :key="row.label"
          >
            <dt class="text-toned">
              {{ row.label }}
            </dt>
            <dd class="min-w-0 wrap-break-word">
              <button
                v-if="row.tab"
                type="button"
                class="text-left underline-offset-2 hover:underline"
                :class="row.warn ? 'text-warning' : ''"
                @click="emit('openTab', row.tab)"
              >
                {{ row.value }}
              </button>
              <span v-else>{{ row.value }}</span>
            </dd>
          </template>
        </dl>
      </section>
    </template>
  </div>
</template>
