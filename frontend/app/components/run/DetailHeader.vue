<script setup lang="ts">
import type { RunOut } from '~/types/run'
import { RUN_SOURCE, runOrigin, runTime } from '~/utils/runs'

/** What was asked, how it went, and where it came from — with the way back
 * there (docs/RUNS_UI_PLAN.md §3.2). The numbers are in the Details tab. */
const props = defineProps<{ run: RunOut }>()

const showFullTask = ref(false)
const isLongTask = computed(() => (props.run.task?.length ?? 0) > 240 || (props.run.task?.split('\n').length ?? 0) > 3)
const origin = computed(() => runOrigin(props.run))
const source = computed(() => props.run.source && props.run.source !== 'manual' ? RUN_SOURCE[props.run.source] : null)
// A multi-step agent's run costs what its steps' runs cost.
const credits = computed(() => props.run.pipeline_view?.credits ?? props.run.credits_used)
// The prompt's pill links to it — for someone who sees it (the API names it then).
const linkTag = resolveComponent('NuxtLink')
</script>

<template>
  <header class="space-y-2">
    <!-- Long tasks (pasted text, URLs with no spaces) wrap anywhere and fold to 3 lines. -->
    <h1
      class="text-xl font-semibold leading-snug whitespace-pre-line wrap-anywhere"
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
      :label="showFullTask ? 'Show less' : 'Show all of it'"
      @click="showFullTask = !showFullTask"
    />

    <div
      class="flex flex-wrap items-center gap-x-3 gap-y-1.5 text-sm text-toned"
      data-testid="run-summary"
    >
      <RunStatusBadge :status="run.status" />
      <NuxtLink
        v-if="run.agent_name"
        :to="`/agents/${run.agent_id}`"
        class="inline-flex items-center gap-1 font-medium text-default underline-offset-2 hover:underline"
      >
        <UIcon
          name="i-lucide-bot"
          class="size-3.5"
        />
        {{ run.agent_name }}
      </NuxtLink>
      <span
        v-else
        class="inline-flex items-center gap-1"
      >
        <UIcon
          name="i-lucide-bot-off"
          class="size-3.5"
        />
        Deleted agent
      </span>
      <span
        v-if="source"
        class="inline-flex items-center gap-1"
        data-testid="run-origin"
      >
        <UIcon
          :name="source.icon"
          class="size-3.5"
        />
        <NuxtLink
          v-if="origin"
          :to="origin.to"
          class="underline underline-offset-2"
        >{{ source.label }} — {{ origin.text }}</NuxtLink>
        <template v-else>{{ source.label }}</template>
      </span>
      <span
        v-if="run.mode === 'research'"
        class="inline-flex items-center gap-1 text-teal-700 dark:text-teal-300"
      >
        <UIcon
          name="i-lucide-telescope"
          class="size-3.5"
        />
        Deep research<template v-if="run.research?.depth"> · {{ run.research.depth }}</template>
      </span>
      <time :datetime="run.created_at">{{ runTime(run.created_at) }}</time>
      <span v-if="run.duration_ms">{{ formatDuration(run.duration_ms) }}<template v-if="(run.waited_ms ?? 0) >= 1000">
        ({{ formatDuration(run.waited_ms!) }} waiting for approval)</template></span>
      <span v-if="credits != null">{{ formatCredits(credits) }}</span>
      <!-- Where its instructions came from: a Prompt Library prompt's version. -->
      <component
        :is="run.prompt_name ? linkTag : 'span'"
        v-if="run.prompt_version"
        :to="run.prompt_name ? `/prompt-library/${run.prompt_template_id}` : undefined"
        class="inline-flex items-center gap-1 text-violet-800 dark:text-violet-200"
        :class="{ 'underline underline-offset-2': run.prompt_name }"
        data-testid="run-prompt"
      >
        <UIcon
          name="i-lucide-scroll-text"
          class="size-3.5"
        />
        Instructions: {{ run.prompt_name || 'Prompt Library' }} · v{{ run.prompt_version }}
      </component>
    </div>
  </header>
</template>
