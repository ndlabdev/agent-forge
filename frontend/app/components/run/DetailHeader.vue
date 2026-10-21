<script setup lang="ts">
import type { RunOut } from '~/types/run'

const props = defineProps<{
  run: RunOut
}>()

// Where a run came from, when not from this app (an eval's runs show in its tab).
const ORIGINS: Record<string, { label: string, title: string, icon: string }> = {
  mcp: { label: 'via MCP', title: 'Called by an MCP client', icon: 'i-lucide-plug' },
  a2a: { label: 'via A2A', title: 'Called by another agent over A2A', icon: 'i-lucide-plug' },
  webhook: { label: 'via webhook', title: 'Started by the agent\'s trigger URL', icon: 'i-lucide-webhook' },
  widget: { label: 'via widget', title: 'Asked through the website widget', icon: 'i-lucide-globe' },
  eval: { label: 'eval', title: 'A case of an eval (tools ran as dry runs)', icon: 'i-lucide-clipboard-check' }
}

const { modelLabels } = useAIModelMaps()

const showFullTask = ref(false)
// The prompt's pill links to it — for someone who sees it (the API names it then).
const linkTag = resolveComponent('NuxtLink')
const isLongTask = computed(() => (props.run.task?.length ?? 0) > 240 || (props.run.task?.split('\n').length ?? 0) > 3)

const modelLabel = computed(() => {
  if (!props.run.model_used) return null
  return modelLabels.value[props.run.model_used] ?? props.run.model_used
})

const metaItems = computed(() => {
  const items: { icon: string, label: string | null, title?: string }[] = []
  if (props.run.model_used) {
    items.push({ icon: 'i-lucide-cpu', label: modelLabel.value })
  }
  if (props.run.duration_ms) {
    items.push({ icon: 'i-lucide-timer', label: formatDuration(props.run.duration_ms) })
  }
  if (props.run.total_tokens) {
    items.push({ icon: 'i-lucide-hash', label: `${props.run.total_tokens.toLocaleString()} tokens` })
  }
  // A multi-step agent's run costs what its steps' runs cost.
  const cost = props.run.pipeline_view?.cost ?? props.run.total_cost
  const credits = props.run.pipeline_view?.credits ?? props.run.credits_used
  if (cost) {
    items.push({ icon: 'i-lucide-dollar-sign', label: formatCost(cost) })
  }
  if (credits != null) {
    items.push({ icon: 'i-lucide-coins', label: formatCredits(credits) })
  }
  const usage = props.run.retrieval_usage
  // Only when retrieval actually ran (embedding / rerank calls), not "~$0.0000" on every run.
  if (usage && (usage.embedding_calls || usage.rerank_calls)) {
    items.push({
      icon: 'i-lucide-search',
      label: `Retrieval ~${formatCost(usage.cost)}`,
      title: `Knowledge retrieval (platform cost, not billed): `
        + `${usage.embedding_calls} embedding call(s), ~${usage.embedding_tokens.toLocaleString()} tokens · `
        + `${usage.rerank_calls} rerank call(s), ${usage.rerank_input_tokens.toLocaleString()} in / `
        + `${usage.rerank_output_tokens.toLocaleString()} out tokens`
    })
  }
  return items
})
</script>

<template>
  <div class="rounded-xl border border-gray-200 dark:border-gray-800 bg-white dark:bg-gray-900 p-6">
    <div class="flex items-start justify-between gap-4">
      <div class="flex-1 min-w-0">
        <div class="flex items-center gap-3 mb-2">
          <NuxtLink
            v-if="run.agent_name"
            :to="`/agents/${run.agent_id}`"
            class="inline-flex items-center gap-1.5 px-2 py-1 rounded-lg bg-primary-50 dark:bg-primary-950 text-primary-600 dark:text-primary-400 text-xs font-medium hover:bg-primary-100 dark:hover:bg-primary-900 transition-colors"
          >
            <UIcon
              name="i-lucide-bot"
              class="w-3 h-3"
            />
            {{ run.agent_name }}
          </NuxtLink>
          <span
            v-else
            class="inline-flex items-center gap-1.5 px-2 py-1 rounded-lg bg-gray-100 dark:bg-gray-800 text-xs text-muted"
          >
            <UIcon
              name="i-lucide-bot-off"
              class="w-3 h-3"
            />
            Deleted agent
          </span>
          <span
            v-if="run.mode === 'research'"
            class="inline-flex items-center gap-1.5 px-2 py-1 rounded-lg bg-teal-50 dark:bg-teal-950/40 text-teal-700 dark:text-teal-300 text-xs font-medium"
          >
            <UIcon
              name="i-lucide-telescope"
              class="w-3 h-3"
            />
            Deep research<template v-if="run.research?.depth"> · {{ run.research.depth }}</template>
          </span>
          <span
            v-if="run.origin && ORIGINS[run.origin]"
            class="inline-flex items-center gap-1.5 px-2 py-1 rounded-lg bg-sky-50 dark:bg-sky-950/40 text-sky-700 dark:text-sky-300 text-xs font-medium"
            :title="ORIGINS[run.origin]!.title"
            data-testid="run-origin"
          >
            <UIcon
              :name="ORIGINS[run.origin]!.icon"
              class="w-3 h-3"
            />
            {{ ORIGINS[run.origin]!.label }}
          </span>
          <!-- Where its instructions came from: a Prompt Library prompt's version. -->
          <component
            :is="run.prompt_name ? linkTag : 'span'"
            v-if="run.prompt_version"
            :to="run.prompt_name ? `/prompt-library/${run.prompt_template_id}` : undefined"
            class="inline-flex items-center gap-1.5 px-2 py-1 rounded-lg bg-violet-50 dark:bg-violet-950/40 text-violet-800 dark:text-violet-200 text-xs font-medium"
            :class="{ 'hover:underline': run.prompt_name }"
            data-testid="run-prompt"
          >
            <UIcon
              name="i-lucide-scroll-text"
              class="w-3 h-3"
            />
            Instructions: {{ run.prompt_name || 'Prompt Library' }} · v{{ run.prompt_version }}
          </component>
        </div>

        <!-- Long tasks (pasted text, URLs with no spaces) wrap anywhere and fold to 3 lines. -->
        <h1
          class="text-lg font-semibold leading-snug whitespace-pre-line wrap-anywhere"
          :class="{ 'line-clamp-3': isLongTask && !showFullTask }"
        >
          {{ run.task }}
        </h1>
        <UButton
          v-if="isLongTask"
          size="xs"
          variant="link"
          color="neutral"
          class="px-0"
          :icon="showFullTask ? 'i-lucide-chevron-up' : 'i-lucide-chevron-down'"
          @click="showFullTask = !showFullTask"
        >
          {{ showFullTask ? 'Show less' : 'Show full task' }}
        </UButton>

        <p class="text-xs text-muted mt-2">
          {{ formatDateTime(run.created_at) }}
        </p>
      </div>

      <RunStatusBadge
        :status="run.status"
        class="shrink-0"
      />
    </div>

    <!-- Meta pills -->
    <div
      v-if="metaItems.length"
      class="flex items-center gap-3 flex-wrap mt-4 pt-4 border-t border-gray-100 dark:border-gray-800"
    >
      <div
        v-for="item in metaItems"
        :key="item.icon"
        class="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-lg bg-gray-50 dark:bg-gray-800 text-xs text-muted"
        :title="item.title"
      >
        <UIcon
          :name="item.icon"
          class="w-3.5 h-3.5"
        />
        {{ item.label }}
      </div>
    </div>
  </div>
</template>
