<script setup lang="ts">
import type { MarketplaceAgentOut } from '~/types/agent'

const { modelLabels } = useAIModelMaps()

const props = defineProps<{
  agent: MarketplaceAgentOut
  cloning: boolean
  disabled: boolean
}>()

defineEmits<{ clone: [id: string] }>()

const { toolLabels: toolLabelMap } = useToolMaps()
const toolLabels = computed(() =>
  props.agent.tools.map(t => toolLabelMap.value[t] ?? t)
)
const visibleTools = computed(() => toolLabels.value.slice(0, 3))
const extraToolsText = computed(() => toolLabels.value.slice(3).join(', '))
// success_rate is already 0–100 (marketplace API returns float(agent.success_rate)).
const successPercent = computed(() => Math.round(props.agent.success_rate))
const successColor = computed(() => getSuccessRateColor(successPercent.value))
</script>

<template>
  <NuxtLink
    :to="`/marketplace/${agent.id}`"
    class="group relative flex flex-col rounded-2xl border border-gray-200 dark:border-gray-800 bg-white dark:bg-gray-900 transition-all duration-200 hover:shadow-lg hover:shadow-gray-200/50 dark:hover:shadow-gray-900/50 hover:border-primary-300 dark:hover:border-primary-700 hover:-translate-y-0.5 no-underline overflow-hidden"
  >
    <!-- Gradient accent top -->
    <div class="h-1 bg-linear-to-r from-primary-400 via-primary-500 to-primary-600 opacity-0 group-hover:opacity-100 transition-opacity duration-200" />

    <!-- Header -->
    <div class="flex items-start gap-3 p-4 pb-2">
      <div class="flex items-center justify-center w-10 h-10 rounded-xl bg-linear-to-br from-primary-50 to-primary-100 dark:from-primary-950 dark:to-primary-900 shrink-0 ring-1 ring-primary-200/50 dark:ring-primary-800/50">
        <UIcon
          name="i-lucide-bot"
          class="w-5 h-5 text-primary-500"
        />
      </div>

      <div class="flex-1 min-w-0">
        <p class="text-sm font-semibold truncate group-hover:text-primary transition-colors">
          {{ agent.name }}
        </p>
        <p class="text-xs text-muted mt-0.5">
          by {{ agent.creator_name }}
        </p>
      </div>

      <!-- Clone action -->
      <UTooltip
        arrow
        text="Clone to my agents"
      >
        <UButton
          icon="i-lucide-copy-plus"
          size="xs"
          color="primary"
          variant="soft"
          :loading="cloning"
          :disabled="disabled"
          aria-label="Clone agent"
          class="opacity-0 group-hover:opacity-100 transition-opacity"
          @click.prevent="$emit('clone', agent.id)"
        />
      </UTooltip>
    </div>

    <!-- Model + Rating row -->
    <div class="flex items-center gap-2 px-4 pb-2">
      <UBadge
        v-if="agent.step_count"
        size="xs"
        color="primary"
        variant="subtle"
        icon="i-lucide-list-checks"
      >
        {{ agent.step_count }} steps
      </UBadge>
      <UBadge
        v-else
        size="xs"
        :color="getModelColor(agent.model_preference)"
        variant="subtle"
      >
        {{ modelLabels[agent.model_preference] ?? agent.model_preference }}
      </UBadge>
      <div
        v-if="agent.review_count > 0"
        class="flex items-center gap-1"
      >
        <MarketplaceStarRating
          :model-value="agent.avg_rating"
          readonly
          size="xs"
        />
        <span class="text-[11px] text-muted font-medium">
          {{ agent.avg_rating.toFixed(1) }}
        </span>
        <span class="text-[11px] text-muted">
          ({{ agent.review_count }})
        </span>
      </div>
    </div>

    <!-- Description -->
    <div
      v-if="agent.description"
      class="px-4 pb-3"
    >
      <p class="text-xs text-muted line-clamp-2">
        {{ agent.description }}
      </p>
    </div>

    <!-- Tools -->
    <div
      v-if="agent.tools.length > 0"
      class="flex items-center gap-1.5 px-4 pb-3 flex-wrap"
    >
      <span
        v-for="(label, idx) in visibleTools"
        :key="agent.tools[idx]"
        class="inline-flex items-center gap-1 px-2 py-0.5 rounded-lg bg-gray-50 dark:bg-gray-800/80 text-[11px] text-muted font-medium ring-1 ring-gray-200/60 dark:ring-gray-700/60"
      >
        <UIcon
          name="i-lucide-wrench"
          class="w-2.5 h-2.5"
        />
        {{ label }}
      </span>
      <UTooltip
        v-if="agent.tools.length > 3"
        arrow
        :text="extraToolsText"
      >
        <span class="text-[11px] text-muted cursor-default font-medium">
          +{{ agent.tools.length - 3 }}
        </span>
      </UTooltip>
    </div>

    <!-- Spacer -->
    <div class="flex-1" />

    <!-- Footer stats -->
    <div class="flex items-center gap-4 px-4 py-2.5 border-t border-gray-100 dark:border-gray-800/80 text-xs text-muted bg-gray-50/50 dark:bg-gray-800/30">
      <UTooltip
        arrow
        text="Clones"
      >
        <span class="flex items-center gap-1">
          <UIcon
            name="i-lucide-copy"
            class="w-3.5 h-3.5"
          />
          {{ formatNumber(agent.clone_count) }}
        </span>
      </UTooltip>
      <UTooltip
        arrow
        text="Total runs"
      >
        <span class="flex items-center gap-1">
          <UIcon
            name="i-lucide-play"
            class="w-3.5 h-3.5"
          />
          {{ formatNumber(agent.total_runs) }}
        </span>
      </UTooltip>
      <UTooltip
        arrow
        text="Success rate"
      >
        <span
          class="flex items-center gap-1"
          :class="successColor"
        >
          <UIcon
            name="i-lucide-check-circle"
            class="w-3.5 h-3.5"
          />
          {{ successPercent }}%
        </span>
      </UTooltip>
      <UTooltip
        arrow
        :text="formatDateTime(agent.created_at)"
      >
        <span class="ml-auto">
          {{ formatTimeAgo(agent.created_at) }}
        </span>
      </UTooltip>
    </div>
  </NuxtLink>
</template>
