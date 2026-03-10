<script setup lang="ts">
import type { WorkflowOut } from '~/types/workflow'

const props = defineProps<{ workflow: WorkflowOut }>()
defineEmits<{ delete: [id: string] }>()

const timeAgo = computed(() => formatTimeAgo(props.workflow.created_at))
</script>

<template>
  <div class="group relative flex flex-col rounded-xl border border-gray-200 dark:border-gray-800 bg-white dark:bg-gray-900 transition-all hover:shadow-md hover:border-gray-300 dark:hover:border-gray-700">
    <!-- Header -->
    <div class="flex items-start gap-3 p-4 pb-3">
      <div class="flex items-center justify-center w-9 h-9 rounded-lg bg-violet-50 dark:bg-violet-950 shrink-0">
        <UIcon
          name="i-lucide-git-branch"
          class="w-4.5 h-4.5 text-violet-600 dark:text-violet-400"
        />
      </div>

      <div class="flex-1 min-w-0">
        <NuxtLink
          :to="`/workflows/${workflow.id}`"
          class="text-sm font-semibold truncate block hover:text-primary transition-colors"
        >
          {{ workflow.name }}
        </NuxtLink>
        <div class="flex items-center gap-1.5 mt-1">
          <UBadge
            size="xs"
            color="neutral"
            variant="subtle"
          >
            {{ workflow.steps.length }} {{ workflow.steps.length === 1 ? 'step' : 'steps' }}
          </UBadge>
        </div>
      </div>

      <!-- Actions -->
      <div class="flex items-center gap-0.5 shrink-0 opacity-0 group-hover:opacity-100 transition-opacity">
        <UTooltip
          arrow
          text="Edit"
        >
          <UButton
            :to="`/workflows/${workflow.id}`"
            icon="i-lucide-pencil"
            size="xs"
            color="neutral"
            variant="ghost"
            aria-label="Edit workflow"
          />
        </UTooltip>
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
            @click="$emit('delete', workflow.id)"
          />
        </UTooltip>
      </div>
    </div>

    <!-- Description -->
    <p
      v-if="workflow.description"
      class="text-xs leading-4 text-muted px-4 pb-3 max-h-9 overflow-hidden line-clamp-2"
    >
      {{ workflow.description }}
    </p>

    <!-- Steps preview -->
    <div class="flex items-center gap-1 px-4 pb-3 flex-wrap">
      <span
        v-for="(step, idx) in workflow.steps.slice(0, 4)"
        :key="idx"
        class="inline-flex items-center gap-1 px-1.5 py-0.5 rounded-md bg-gray-100 dark:bg-gray-800 text-[11px] text-muted font-medium"
      >
        {{ step.step_number }}
      </span>
      <span
        v-if="workflow.steps.length > 4"
        class="text-[11px] text-muted"
      >
        +{{ workflow.steps.length - 4 }}
      </span>
    </div>

    <!-- Footer stats -->
    <div class="flex items-center gap-4 px-4 py-2.5 border-t border-gray-100 dark:border-gray-800 text-xs text-muted mt-auto">
      <span class="flex items-center gap-1">
        <UIcon
          name="i-lucide-play"
          class="w-3.5 h-3.5"
        />
        {{ workflow.total_runs }} runs
      </span>
      <span class="ml-auto">
        {{ timeAgo }}
      </span>
    </div>
  </div>
</template>
