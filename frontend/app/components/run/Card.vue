<script setup lang="ts">
import type { RunOut } from '~/types/run'
import { RUN_SOURCE } from '~/utils/runs'

const props = withDefaults(defineProps<{
  run: RunOut
  selectable?: boolean
  selected?: boolean
  /** Compare is full: unselected ones can't be picked. */
  full?: boolean
}>(), {
  selectable: false,
  selected: false,
  full: false
})

const emit = defineEmits<{ 'toggle-select': [] }>()

const statusIndicator = computed(() => getStatusIndicator(props.run.status))

const timeAgo = computed(() => formatTimeAgo(props.run.created_at))
// "Started here" needs no label; the rest say where they came from.
const source = computed(() => props.run.source && props.run.source !== 'manual' ? RUN_SOURCE[props.run.source] : null)
// Compare: a real checkbox, and the whole card is its label (docs/RUNS_UI_PLAN.md R4).
const checkId = useId()
</script>

<template>
  <article
    class="group relative flex items-start gap-3 sm:gap-4 rounded-xl border p-3 sm:p-4 transition-all focus-within:ring-2 focus-within:ring-primary"
    :class="[
      selected
        ? 'border-primary bg-primary-50 dark:bg-primary-950/30 shadow-sm'
        : 'border-default bg-default hover:shadow-md hover:border-accented'
    ]"
    data-testid="run-card"
  >
    <!-- Checkbox (compare mode) -->
    <UCheckbox
      v-if="selectable"
      :id="checkId"
      :model-value="selected"
      :disabled="full && !selected"
      :aria-label="`Compare: ${run.task.slice(0, 80)}`"
      class="relative z-10 shrink-0 mt-0.5"
      @update:model-value="emit('toggle-select')"
    />

    <!-- Status indicator dot -->
    <div
      v-else
      class="flex items-center justify-center shrink-0 h-5"
      aria-hidden="true"
    >
      <span
        class="w-2.5 h-2.5 rounded-full ring-4"
        :class="[statusIndicator.color, statusIndicator.ring, { 'animate-pulse': run.status === 'running' }]"
      />
    </div>

    <!-- Content -->
    <div class="flex-1 min-w-0">
      <div class="flex items-start gap-3">
        <p class="text-sm font-medium line-clamp-2 wrap-break-word min-w-0 flex-1">
          <label
            v-if="selectable"
            :for="checkId"
            class="cursor-pointer after:absolute after:inset-0 after:rounded-xl"
          >{{ run.task }}</label>
          <NuxtLink
            v-else
            :to="`/runs/${run.id}`"
            class="after:absolute after:inset-0 after:rounded-xl focus:outline-none group-hover:underline underline-offset-2"
          >{{ run.task }}</NuxtLink>
        </p>
        <RunStatusBadge
          :status="run.status"
          class="shrink-0"
        />
      </div>
      <div class="flex flex-wrap items-center gap-x-2 gap-y-1 mt-1.5 text-xs text-toned">
        <span
          v-if="run.agent_name"
          class="inline-flex items-center gap-1 font-medium text-default min-w-0 max-w-full"
        >
          <UIcon
            name="i-lucide-bot"
            class="size-3 shrink-0"
          />
          <span class="truncate">{{ run.agent_name }}</span>
        </span>
        <span
          v-if="source"
          class="inline-flex items-center gap-1"
          data-testid="run-source"
        >
          <UIcon
            :name="source.icon"
            class="size-3"
          />
          {{ source.label }}
        </span>
        <span
          v-if="run.sub_agent_runs"
          class="inline-flex items-center gap-1 text-violet-700 dark:text-violet-300"
          data-testid="run-sub-agents"
        >
          <UIcon
            name="i-lucide-users"
            class="size-3"
          />
          {{ run.sub_agent_runs }} sub-agent{{ run.sub_agent_runs === 1 ? '' : 's' }}
        </span>
        <span
          v-if="run.mode === 'research'"
          class="inline-flex items-center gap-1 text-teal-700 dark:text-teal-300"
        >
          <UIcon
            name="i-lucide-telescope"
            class="size-3"
          />
          Research
        </span>
        <span
          v-if="run.run_by"
          class="inline-flex items-center gap-1 text-sky-800 dark:text-sky-200"
        >
          <UIcon
            name="i-lucide-user"
            class="size-3"
          />
          {{ run.run_by }}
        </span>
        <span>{{ timeAgo }}</span>
        <span v-if="run.duration_ms">· {{ formatDuration(run.duration_ms) }}</span>
        <span v-if="run.credits_used">· {{ formatCredits(run.credits_used) }}</span>
      </div>
      <p
        v-if="run.error_message && (run.status === 'error' || run.status === 'timeout')"
        class="mt-1 text-xs text-error line-clamp-1"
      >
        {{ run.error_message }}
      </p>
    </div>
  </article>
</template>
