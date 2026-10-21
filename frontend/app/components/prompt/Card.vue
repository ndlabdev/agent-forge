<script setup lang="ts">
import type { PromptTemplate } from '~/types/prompt'
import { PROMPT_CATEGORY_LABEL } from '~/utils/promptLibrary'

/** A prompt in the Library list (docs/PROMPT_LIBRARY_PLAN.md §8.2): whose it
 * is, its live version, drafts, what it takes, and whether agents use it. */
const props = defineProps<{ template: PromptTemplate }>()

const vars = computed(() => props.template.live_variables ?? [])
const used = computed(() => props.template.used_by ?? 0)
const runs = computed(() => props.template.runs_30d ?? 0)
</script>

<template>
  <article class="group relative flex flex-col rounded-2xl border border-default bg-default transition hover:shadow-md hover:border-accented focus-within:ring-2 focus-within:ring-primary">
    <div class="flex items-start gap-3 p-4 pb-2">
      <div class="flex items-center justify-center size-10 rounded-xl bg-violet-50 dark:bg-violet-950 shrink-0">
        <UIcon
          :name="template.icon || 'i-lucide-file-text'"
          class="size-5 text-violet-700 dark:text-violet-300"
        />
      </div>
      <div class="flex-1 min-w-0">
        <h3 class="text-base font-semibold leading-snug">
          <!-- The whole card opens it. -->
          <NuxtLink
            :to="`/prompt-library/${template.id}`"
            class="hover:underline after:absolute after:inset-0 after:content-[''] focus-visible:outline-none"
          >
            {{ template.name }}
          </NuxtLink>
        </h3>
        <p class="mt-0.5 text-xs text-toned flex flex-wrap items-center gap-x-1.5">
          <span>{{ template.org_id ? (template.org_name || 'Organization') : 'Yours' }}</span>
          <span aria-hidden="true">·</span>
          <span>Live v{{ template.current_version }}</span>
          <template v-if="template.drafts">
            <span aria-hidden="true">·</span>
            <span class="text-warning font-medium">{{ template.drafts }} draft{{ template.drafts > 1 ? 's' : '' }}</span>
          </template>
        </p>
      </div>
    </div>

    <p
      v-if="template.description"
      class="px-4 text-sm text-toned line-clamp-2"
    >
      {{ template.description }}
    </p>

    <div
      v-if="vars.length"
      class="px-4 pt-2.5 flex flex-wrap gap-1.5"
      :aria-label="`Variables: ${vars.join(', ')}`"
    >
      <span
        v-for="v in vars.slice(0, 3)"
        :key="v"
        class="font-mono text-xs rounded px-1.5 py-0.5 bg-violet-50 text-violet-900 dark:bg-violet-950 dark:text-violet-100 ring-1 ring-inset ring-violet-200 dark:ring-violet-800"
      >{{ v }}</span>
      <span
        v-if="vars.length > 3"
        class="text-xs text-toned self-center"
      >+{{ vars.length - 3 }}</span>
    </div>

    <div class="flex-1" />

    <div class="mt-3 flex items-center gap-3 px-4 py-2.5 border-t border-default text-xs text-toned">
      <span
        v-if="used"
        class="inline-flex items-center gap-1"
      >
        <UIcon
          name="i-lucide-bot"
          class="size-3.5"
        />
        Used by {{ used }} agent{{ used > 1 ? 's' : '' }}<template v-if="runs"> · {{ runs.toLocaleString() }} run{{ runs > 1 ? 's' : '' }} in 30 days</template>
      </span>
      <span v-else>Not used yet</span>
      <span class="ml-auto shrink-0">{{ PROMPT_CATEGORY_LABEL[template.category] ?? 'Other' }} · {{ formatTimeAgo(template.updated_at) }}</span>
    </div>
  </article>
</template>
