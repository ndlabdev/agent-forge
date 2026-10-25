<script setup lang="ts">
import type { RunOut } from '~/types/run'
import { RUN_SOURCE, runOrigin, runTime } from '~/utils/runs'

/** A run's numbers and ids (docs/RUNS_UI_PLAN.md §3.2 Details). */
const props = defineProps<{ run: RunOut }>()

const { modelLabels } = useAIModelMaps()
const origin = computed(() => runOrigin(props.run))

const rows = computed(() => {
  const r = props.run
  const out: { label: string, value: string, title?: string, to?: string, mono?: boolean }[] = []
  const source = r.source ? RUN_SOURCE[r.source] : null
  if (source) out.push({ label: 'Started', value: origin.value ? `${source.label} — ${origin.value.text}` : source.label, to: origin.value?.to })
  if (r.model_used) out.push({ label: 'Model', value: modelLabels.value[r.model_used] ?? r.model_used })
  if (r.total_tokens) out.push({ label: 'Tokens', value: r.total_tokens.toLocaleString() })
  // A multi-step agent's run costs what its steps' runs cost.
  const cost = r.pipeline_view?.cost ?? r.total_cost
  const credits = r.pipeline_view?.credits ?? r.credits_used
  if (cost) out.push({ label: 'Model cost', value: formatCost(cost) })
  if (credits != null) out.push({ label: 'Credits', value: formatCredits(credits) })
  const usage = r.retrieval_usage
  if (usage && (usage.embedding_calls || usage.rerank_calls)) {
    out.push({
      label: 'Knowledge retrieval',
      value: `~${formatCost(usage.cost)} (platform, not billed)`,
      title: `${usage.embedding_calls} embedding call(s), ~${usage.embedding_tokens.toLocaleString()} tokens · `
        + `${usage.rerank_calls} rerank call(s), ${usage.rerank_input_tokens.toLocaleString()} in / `
        + `${usage.rerank_output_tokens.toLocaleString()} out tokens`
    })
  }
  if (r.prompt_version) {
    out.push({
      label: 'Instructions', value: `${r.prompt_name || 'Prompt Library'} · v${r.prompt_version}`,
      to: r.prompt_name ? `/prompt-library/${r.prompt_template_id}` : undefined
    })
  }
  out.push({ label: 'Created', value: runTime(r.created_at) })
  if (r.started_at) out.push({ label: 'Started at', value: runTime(r.started_at) })
  if (r.completed_at) out.push({ label: 'Finished', value: runTime(r.completed_at) })
  if (r.duration_ms) out.push({ label: 'Took', value: formatDuration(r.duration_ms) })
  // Part of that: waiting for a person to approve its tools — not time it worked.
  if ((r.waited_ms ?? 0) >= 1000) {
    out.push({ label: 'Waiting for approval', value: formatDuration(r.waited_ms!) })
    if (r.duration_ms) out.push({ label: 'Working', value: formatDuration(Math.max(r.duration_ms - r.waited_ms!, 0)) })
  }
  out.push({ label: 'Run id', value: r.id, mono: true })
  return out
})
</script>

<template>
  <dl
    class="grid grid-cols-1 sm:grid-cols-[12rem_minmax(0,1fr)] gap-x-6 gap-y-2 text-sm rounded-xl border border-default p-4 sm:p-5"
    data-testid="run-details"
  >
    <template
      v-for="row in rows"
      :key="row.label"
    >
      <dt class="text-toned">
        {{ row.label }}
      </dt>
      <dd
        class="min-w-0 wrap-break-word"
        :class="{ 'font-mono text-xs break-all': row.mono }"
        :title="row.title"
      >
        <NuxtLink
          v-if="row.to"
          :to="row.to"
          class="underline underline-offset-2"
        >
          {{ row.value }}
        </NuxtLink>
        <template v-else>
          {{ row.value }}
        </template>
      </dd>
    </template>
  </dl>
</template>
