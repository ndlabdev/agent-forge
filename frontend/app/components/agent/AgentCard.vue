<script setup lang="ts">
import type { AgentOut } from '~/types/api'

defineProps<{ agent: AgentOut }>()
defineEmits<{ delete: [id: string] }>()

const modelLabel: Record<string, string> = {
  'auto': 'Auto',
  'claude-haiku-4-5-20251001': 'Haiku',
  'claude-sonnet-4-6': 'Sonnet'
}
</script>

<template>
  <UCard>
    <div class="flex items-start justify-between gap-3">
      <div class="flex-1 min-w-0">
        <div class="flex items-center gap-2 flex-wrap">
          <h3 class="text-base font-semibold truncate">{{ agent.name }}</h3>
          <UBadge size="xs" color="neutral" variant="subtle">
            {{ modelLabel[agent.model_preference] ?? agent.model_preference }}
          </UBadge>
          <UBadge v-if="agent.is_public" size="xs" color="primary" variant="subtle">
            Public
          </UBadge>
        </div>
        <p v-if="agent.description" class="text-sm text-muted mt-1 line-clamp-2">
          {{ agent.description }}
        </p>
      </div>
      <div class="flex items-center gap-1 shrink-0">
        <UButton
          :to="`/dashboard/agents/${agent.id}`"
          icon="i-lucide-pencil"
          size="xs"
          color="neutral"
          variant="ghost"
          aria-label="Edit agent"
        />
        <UButton
          icon="i-lucide-trash-2"
          size="xs"
          color="error"
          variant="ghost"
          aria-label="Delete agent"
          @click="$emit('delete', agent.id)"
        />
      </div>
    </div>

    <div class="flex items-center gap-4 mt-3 pt-3 border-t border-gray-100 dark:border-gray-800 text-xs text-muted">
      <span class="flex items-center gap-1">
        <UIcon name="i-lucide-play" class="w-3.5 h-3.5" />
        {{ agent.total_runs }} runs
      </span>
      <span class="flex items-center gap-1">
        <UIcon name="i-lucide-check-circle" class="w-3.5 h-3.5" />
        {{ Math.round(agent.success_rate * 100) }}% success
      </span>
      <span class="flex items-center gap-1">
        <UIcon name="i-lucide-wrench" class="w-3.5 h-3.5" />
        {{ agent.tools.length }} tools
      </span>
    </div>
  </UCard>
</template>
