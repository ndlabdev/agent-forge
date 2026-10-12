<script setup lang="ts">
import type { MarketplaceAgentOut } from '~/types/agent'

const props = defineProps<{
  agent: MarketplaceAgentOut
}>()

const { modelLabels } = useAIModelMaps()
</script>

<template>
  <div class="rounded-2xl border border-gray-200 dark:border-gray-800 bg-white dark:bg-gray-900 p-6">
    <div class="grid grid-cols-1 sm:grid-cols-2 gap-6">
      <div class="space-y-1">
        <p class="text-xs text-muted font-medium">
          Model
        </p>
        <div class="flex items-center gap-2">
          <UIcon
            name="i-lucide-cpu"
            class="w-4 h-4 text-muted"
          />
          <p class="text-sm font-medium">
            {{ agent.step_count ? 'Set by each step\'s agent' : modelLabels[agent.model_preference] ?? agent.model_preference }}
          </p>
        </div>
      </div>
      <div class="space-y-1">
        <p class="text-xs text-muted font-medium">
          Created
        </p>
        <div class="flex items-center gap-2">
          <UIcon
            name="i-lucide-calendar"
            class="w-4 h-4 text-muted"
          />
          <p class="text-sm font-medium">
            {{ formatDateTime(agent.created_at) }}
          </p>
        </div>
      </div>
      <div class="space-y-1">
        <p class="text-xs text-muted font-medium">
          Last updated
        </p>
        <div class="flex items-center gap-2">
          <UIcon
            name="i-lucide-clock"
            class="w-4 h-4 text-muted"
          />
          <p class="text-sm font-medium">
            {{ formatDateTime(agent.updated_at) }}
          </p>
        </div>
      </div>
      <div class="space-y-1">
        <p class="text-xs text-muted font-medium">
          Tools
        </p>
        <div class="flex items-center gap-2">
          <UIcon
            name="i-lucide-wrench"
            class="w-4 h-4 text-muted"
          />
          <p class="text-sm font-medium">
            {{ agent.step_count ? `${agent.step_count} steps — cloning also copies the agents they use` : `${agent.tools.length} tools configured` }}
          </p>
        </div>
      </div>
    </div>
  </div>
</template>
