<script setup lang="ts">
import type { WorkflowOut } from '~/types/workflow'

const props = defineProps<{ workflow: WorkflowOut }>()
defineEmits<{ delete: [id: string] }>()

const timeAgo = computed(() => formatTimeAgo(props.workflow.created_at))

const visibleSteps = computed(() => props.workflow.steps.slice(0, 3))

type Step = WorkflowOut['steps'][number]
const STEP_PILL: Record<string, { icon: string, tint: string }> = {
  condition: { icon: 'i-lucide-git-branch', tint: 'bg-amber-100 dark:bg-amber-900/30 text-amber-700 dark:text-amber-300' },
  parallel: { icon: 'i-lucide-split', tint: 'bg-sky-100 dark:bg-sky-900/30 text-sky-700 dark:text-sky-300' },
  approval: { icon: 'i-lucide-user-check', tint: 'bg-emerald-100 dark:bg-emerald-900/30 text-emerald-700 dark:text-emerald-300' }
}
function stepLabel(step: Step): string {
  switch (step.step_type) {
    case 'condition': return 'If/Else'
    case 'parallel': return `${step.branches?.length ?? 0}× parallel`
    case 'approval': return 'Approval'
    default: return step.agent_name || `Step ${step.step_number}`
  }
}
const extraCount = computed(() => Math.max(0, props.workflow.steps.length - 3))
</script>

<template>
  <NuxtLink
    :to="`/workflows/${workflow.id}`"
    class="group relative flex flex-col rounded-xl border border-default bg-default transition-all hover:shadow-md hover:border-[var(--ui-border-accented)]"
  >
    <!-- Header -->
    <div class="flex items-start gap-3 p-4 pb-3">
      <div class="flex items-center justify-center w-9 h-9 rounded-lg bg-violet-50 dark:bg-violet-950/50 shrink-0">
        <UIcon
          name="i-lucide-workflow"
          class="w-4.5 h-4.5 text-violet-600 dark:text-violet-400"
        />
      </div>

      <div class="flex-1 min-w-0">
        <span class="text-sm font-semibold truncate block group-hover:text-[var(--ui-primary)] transition-colors">
          {{ workflow.name }}
        </span>
        <div class="flex items-center gap-1.5 mt-1">
          <UBadge
            :color="workflow.is_active ? 'success' : 'neutral'"
            variant="subtle"
            size="xs"
          >
            {{ workflow.is_active ? 'Active' : 'Inactive' }}
          </UBadge>
          <UBadge
            color="neutral"
            variant="outline"
            size="xs"
          >
            {{ workflow.steps.length }} {{ workflow.steps.length === 1 ? 'step' : 'steps' }}
          </UBadge>
        </div>
      </div>

      <!-- Actions -->
      <div class="flex items-center gap-0.5 shrink-0 opacity-0 group-hover:opacity-100 transition-opacity">
        <UTooltip
          arrow
          text="Delete"
        >
          <UButton
            icon="i-lucide-trash-2"
            size="xs"
            color="error"
            variant="ghost"
            aria-label="Delete workflow"
            @click.prevent="$emit('delete', workflow.id)"
          />
        </UTooltip>
      </div>
    </div>

    <!-- Description (padding on the wrapper: on the clamped element itself a
         third line would show through it) -->
    <div
      v-if="workflow.description"
      class="px-4 pb-3"
    >
      <p class="text-xs leading-relaxed text-muted line-clamp-2">
        {{ workflow.description }}
      </p>
    </div>

    <!-- Pipeline visualization -->
    <div class="px-4 pb-3">
      <div class="flex items-center gap-1.5 overflow-hidden">
        <template
          v-for="(step, idx) in visibleSteps"
          :key="idx"
        >
          <!-- Connector arrow -->
          <UIcon
            v-if="idx > 0"
            name="i-lucide-chevron-right"
            class="w-3 h-3 text-muted/50 shrink-0"
          />
          <!-- Step pill (shrinks with an ellipsis instead of being cut at the card's edge) -->
          <span
            class="inline-flex items-center gap-1 px-2 py-1 rounded-md text-[11px] font-medium max-w-28"
            :class="STEP_PILL[step.step_type] ? [STEP_PILL[step.step_type]!.tint, 'shrink-0'] : 'bg-elevated text-muted min-w-0'"
          >
            <UIcon
              :name="STEP_PILL[step.step_type]?.icon ?? 'i-lucide-bot'"
              class="w-3 h-3 shrink-0"
              :class="STEP_PILL[step.step_type] ? '' : 'text-violet-500/70'"
            />
            <span class="truncate">{{ stepLabel(step) }}</span>
          </span>
        </template>
        <template v-if="extraCount > 0">
          <UIcon
            name="i-lucide-chevron-right"
            class="w-3 h-3 text-muted/50 shrink-0"
          />
          <span class="inline-flex items-center px-2 py-1 rounded-md bg-elevated text-[11px] text-muted font-medium shrink-0">
            +{{ extraCount }}
          </span>
        </template>
      </div>
    </div>

    <!-- Footer stats -->
    <div class="flex items-center gap-4 px-4 py-2.5 border-t border-default text-xs text-muted mt-auto">
      <span class="flex items-center gap-1">
        <UIcon
          name="i-lucide-play"
          class="w-3.5 h-3.5"
        />
        {{ workflow.total_runs }} {{ workflow.total_runs === 1 ? 'run' : 'runs' }}
      </span>
      <span class="ml-auto">
        {{ timeAgo }}
      </span>
    </div>
  </NuxtLink>
</template>
