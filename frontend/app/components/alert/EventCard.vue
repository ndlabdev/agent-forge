<script setup lang="ts">
import type { AlertEventOut } from '~/types/alert'
import { ALERT_METRIC_ICONS } from '~/utils/constants'

const METRIC_COLORS: Record<string, { bg: string, text: string }> = {
  error_rate: { bg: 'bg-red-100 dark:bg-red-900/30', text: 'text-red-600 dark:text-red-400' },
  consecutive_failures: { bg: 'bg-orange-100 dark:bg-orange-900/30', text: 'text-orange-600 dark:text-orange-400' },
  cost_per_day: { bg: 'bg-amber-100 dark:bg-amber-900/30', text: 'text-amber-600 dark:text-amber-400' },
  avg_duration: { bg: 'bg-blue-100 dark:bg-blue-900/30', text: 'text-blue-600 dark:text-blue-400' },
  run_count: { bg: 'bg-violet-100 dark:bg-violet-900/30', text: 'text-violet-600 dark:text-violet-400' }
}

const DEFAULT_COLOR = { bg: 'bg-red-100 dark:bg-red-900/30', text: 'text-red-600 dark:text-red-400' }

const props = defineProps<{
  event: AlertEventOut
}>()

const timeAgo = computed(() => formatTimeAgo(props.event.created_at))

const icon = computed(() => ALERT_METRIC_ICONS[props.event.metric] ?? 'i-lucide-bell')
const color = computed(() => METRIC_COLORS[props.event.metric] ?? DEFAULT_COLOR)
</script>

<template>
  <div class="flex items-start gap-3.5 p-4 rounded-xl border border-default bg-default transition-shadow hover:shadow-sm">
    <div
      class="flex items-center justify-center size-9 rounded-lg shrink-0"
      :class="color.bg"
    >
      <UIcon
        :name="icon"
        class="size-4"
        :class="color.text"
      />
    </div>
    <div class="flex-1 min-w-0">
      <p class="text-sm font-medium leading-snug">
        {{ event.message }}
      </p>
      <div class="flex items-center gap-1.5 mt-1.5 text-xs text-muted">
        <UBadge
          v-if="event.rule_name"
          size="xs"
          color="neutral"
          variant="subtle"
        >
          {{ event.rule_name }}
        </UBadge>
        <UBadge
          v-if="event.agent_name"
          size="xs"
          color="primary"
          variant="subtle"
        >
          {{ event.agent_name }}
        </UBadge>
      </div>
    </div>
    <UTooltip
      arrow
      :text="formatDateTime(event.created_at)"
    >
      <span class="text-xs text-muted shrink-0 whitespace-nowrap">
        {{ timeAgo }}
      </span>
    </UTooltip>
  </div>
</template>
