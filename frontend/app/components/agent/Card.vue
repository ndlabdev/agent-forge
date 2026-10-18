<script setup lang="ts">
import { SHARE_LEVELS } from '~/utils/constants'
import type { AgentOut } from '~/types/agent'

const props = defineProps<{ agent: AgentOut }>()
defineEmits<{ delete: [id: string], run: [id: string] }>()

const timeAgo = computed(() => formatTimeAgo(props.agent.created_at))

const { modelLabels } = useAIModelMaps()
const modelColor = computed(() => getModelColor(props.agent.model_preference))

// agent.success_rate is already a 0–100 percentage (backend _update_agent_stats
// / Agent.success_rate DECIMAL(5,2)). Do NOT multiply by 100.
const successColor = computed(() => getSuccessRateColor(Math.round(props.agent.success_rate)))

const { toolLabels: toolLabelMap } = useToolMaps()
const toolLabelList = computed(() =>
  props.agent.tools.map(t => toolLabelMap.value[t] ?? t)
)
const visibleTools = computed(() => toolLabelList.value.slice(0, 3))
const extraToolsText = computed(() => toolLabelList.value.slice(3).join(', '))
</script>

<template>
  <div class="group relative flex flex-col rounded-xl border border-gray-200 dark:border-gray-800 bg-white dark:bg-gray-900 transition-all hover:shadow-md hover:border-gray-300 dark:hover:border-gray-700">
    <!-- Header -->
    <div class="flex items-start gap-3 p-4 pb-3">
      <div class="flex items-center justify-center w-9 h-9 rounded-lg bg-primary-50 dark:bg-primary-950 shrink-0">
        <UIcon
          name="i-lucide-bot"
          class="w-4.5 h-4.5 text-primary"
        />
      </div>

      <div class="flex-1 min-w-0">
        <NuxtLink
          :to="`/agents/${agent.id}`"
          class="text-sm font-semibold truncate block hover:text-primary transition-colors"
        >
          {{ agent.name }}
        </NuxtLink>
        <div class="flex items-center gap-1.5 mt-1">
          <UBadge
            v-if="agent.pipeline?.length"
            size="xs"
            color="primary"
            variant="subtle"
            icon="i-lucide-list-checks"
          >
            {{ agent.pipeline.length }} steps
          </UBadge>
          <UBadge
            v-else
            size="xs"
            :color="modelColor"
            variant="subtle"
          >
            {{ modelLabels[agent.model_preference] ?? agent.model_preference }}
          </UBadge>
          <UBadge
            v-if="agent.org_id"
            :color="agent.access === 'manage' ? 'warning' : 'info'"
            variant="subtle"
            size="xs"
            :title="agent.access === 'manage' ? 'The organization\'s agent — you manage it' : 'Shared with you'"
          >
            {{ agent.access === 'manage' ? 'Organization' : `Shared · ${SHARE_LEVELS.find(l => l.value === agent.access)?.label ?? 'Use'}` }}
          </UBadge>
          <UBadge
            v-if="agent.is_public"
            size="xs"
            color="info"
            variant="subtle"
          >
            Public
          </UBadge>
        </div>
      </div>

      <!-- Actions -->
      <div class="flex items-center gap-0.5 shrink-0 opacity-0 group-hover:opacity-100 transition-opacity">
        <UTooltip
          arrow
          text="Run"
        >
          <UButton
            icon="i-lucide-play"
            size="xs"
            color="primary"
            variant="ghost"
            aria-label="Run agent"
            @click="$emit('run', agent.id)"
          />
        </UTooltip>
        <UTooltip
          arrow
          text="Edit"
        >
          <UButton
            :to="`/agents/${agent.id}`"
            icon="i-lucide-pencil"
            size="xs"
            color="neutral"
            variant="ghost"
            aria-label="Edit agent"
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
            aria-label="Delete agent"
            @click="$emit('delete', agent.id)"
          />
        </UTooltip>
      </div>
    </div>

    <!-- Description -->
    <UTooltip
      v-if="agent.description"
      :text="agent.description"
      :delay-duration="500"
    >
      <p class="text-xs leading-4 text-muted px-4 pb-3 max-h-9 overflow-hidden line-clamp-2">
        {{ agent.description }}
      </p>
    </UTooltip>

    <!-- Tools -->
    <div
      v-if="agent.tools.length > 0"
      class="flex items-center gap-1.5 px-4 pb-3 flex-wrap"
    >
      <span
        v-for="(label, idx) in visibleTools"
        :key="agent.tools[idx]"
        class="inline-flex items-center gap-1 px-1.5 py-0.5 rounded-md bg-gray-100 dark:bg-gray-800 text-[11px] text-muted font-medium"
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
        <span class="text-[11px] text-muted cursor-default">
          +{{ agent.tools.length - 3 }}
        </span>
      </UTooltip>
    </div>

    <!-- Footer stats -->
    <div class="flex items-center gap-4 px-4 py-2.5 border-t border-gray-100 dark:border-gray-800 text-xs text-muted mt-auto">
      <UTooltip
        arrow
        text="Total runs"
      >
        <span class="flex items-center gap-1">
          <UIcon
            name="i-lucide-play"
            class="w-3.5 h-3.5"
          />
          {{ agent.total_runs }}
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
          {{ Math.round(agent.success_rate) }}%
        </span>
      </UTooltip>
      <UTooltip
        arrow
        :text="formatDateTime(agent.created_at)"
      >
        <span class="ml-auto">
          {{ timeAgo }}
        </span>
      </UTooltip>
    </div>
  </div>
</template>
