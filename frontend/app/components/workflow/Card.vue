<script setup lang="ts">
import type { WorkflowOut } from '~/types/workflow'

const props = defineProps<{ workflow: WorkflowOut }>()
defineEmits<{ delete: [id: string] }>()

const timeAgo = computed(() => formatTimeAgo(props.workflow.created_at))

const visibleSteps = computed(() => props.workflow.steps.slice(0, 3))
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

    <!-- Description -->
    <p
      v-if="workflow.description"
      class="text-xs leading-relaxed text-muted px-4 pb-3 line-clamp-2"
    >
      {{ workflow.description }}
    </p>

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
          <!-- Step pill -->
          <span
            class="inline-flex items-center gap-1 px-2 py-1 rounded-md text-[11px] font-medium truncate max-w-28 shrink-0"
            :class="step.step_type === 'condition'
              ? 'bg-amber-100 dark:bg-amber-900/30 text-amber-700 dark:text-amber-300'
              : 'bg-elevated text-muted'"
          >
            <UIcon
              :name="step.step_type === 'condition' ? 'i-lucide-git-branch' : 'i-lucide-bot'"
              class="w-3 h-3 shrink-0"
              :class="step.step_type === 'condition' ? '' : 'text-violet-500/70'"
            />
            <span class="truncate">{{ step.step_type === 'condition' ? 'If/Else' : (step.agent_name || `Step ${step.step_number}`) }}</span>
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
