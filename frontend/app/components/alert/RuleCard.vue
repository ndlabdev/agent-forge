<script setup lang="ts">
import type { AlertRuleOut } from '~/types/alert'
import { ALERT_METRIC_LABELS, ALERT_OPERATOR_LABELS, ALERT_METRIC_ICONS } from '~/utils/constants'

const props = defineProps<{
  rule: AlertRuleOut
  /** On an agent's own Alerts tab: no agent badge, no delete. */
  inAgent?: boolean
}>()

defineEmits<{
  toggle: []
  delete: []
}>()

const metricLabel = computed(() => ALERT_METRIC_LABELS[props.rule.metric] ?? props.rule.metric)
const metricIcon = computed(() => ALERT_METRIC_ICONS[props.rule.metric] ?? 'i-lucide-activity')

const thresholdLabel = computed(() => {
  const op = ALERT_OPERATOR_LABELS[props.rule.operator] ?? props.rule.operator
  if (props.rule.metric === 'error_rate') return `${op} ${props.rule.threshold}%`
  if (props.rule.metric === 'cost_per_day') return `${op} $${props.rule.threshold}`
  if (props.rule.metric === 'avg_duration') return `${op} ${props.rule.threshold}ms`
  return `${op} ${props.rule.threshold}`
})

const timeAgo = computed(() =>
  props.rule.last_triggered_at ? formatTimeAgo(props.rule.last_triggered_at) : null
)

const iconColorClass = computed(() => {
  const colors: Record<string, string> = {
    error_rate: 'bg-red-100 dark:bg-red-900/30 text-red-600 dark:text-red-400',
    consecutive_failures: 'bg-orange-100 dark:bg-orange-900/30 text-orange-600 dark:text-orange-400',
    cost_per_day: 'bg-amber-100 dark:bg-amber-900/30 text-amber-600 dark:text-amber-400',
    avg_duration: 'bg-blue-100 dark:bg-blue-900/30 text-blue-600 dark:text-blue-400',
    run_count: 'bg-violet-100 dark:bg-violet-900/30 text-violet-600 dark:text-violet-400'
  }
  return colors[props.rule.metric] ?? 'bg-gray-100 dark:bg-gray-900/30 text-gray-600 dark:text-gray-400'
})
</script>

<template>
  <div
    class="flex items-center gap-4 px-5 py-4 bg-default transition-all"
    :class="rule.is_active ? 'hover:bg-elevated/50' : ''"
  >
    <!-- Metric icon -->
    <div
      class="flex items-center justify-center size-10 rounded-xl shrink-0"
      :class="iconColorClass"
    >
      <UIcon
        :name="metricIcon"
        class="size-5"
      />
    </div>

    <!-- Content -->
    <div class="flex-1 min-w-0">
      <div class="flex items-center gap-2 flex-wrap">
        <NuxtLink
          :to="`/alerts/${rule.id}`"
          class="text-sm font-semibold hover:text-primary transition-colors truncate"
        >
          {{ rule.name }}
        </NuxtLink>
        <UBadge
          v-if="!rule.is_active"
          size="xs"
          color="neutral"
          variant="outline"
          label="Paused"
        />
        <UBadge
          v-if="!inAgent && rule.agent_name"
          size="xs"
          color="neutral"
          variant="subtle"
        >
          {{ rule.agent_name }}
        </UBadge>
        <UBadge
          v-else-if="!inAgent"
          size="xs"
          color="primary"
          variant="subtle"
        >
          All Agents
        </UBadge>
      </div>

      <div class="flex items-center gap-2 mt-1 text-xs text-toned">
        <span class="font-medium">{{ metricLabel }}</span>
        <span>{{ thresholdLabel }}</span>
        <span>&middot;</span>
        <span>{{ rule.window_minutes }}m window</span>
      </div>

      <div class="flex items-center gap-3 mt-1.5">
        <span
          v-if="rule.channel_in_app"
          class="inline-flex items-center gap-1 text-[11px] text-toned"
        >
          <UIcon
            name="i-lucide-bell"
            class="size-3"
          />
          In-app
        </span>
        <span
          v-if="rule.channel_email"
          class="inline-flex items-center gap-1 text-[11px] text-toned"
        >
          <UIcon
            name="i-lucide-mail"
            class="size-3"
          />
          Email
        </span>
        <span
          v-if="timeAgo"
          class="inline-flex items-center gap-1 text-[11px] text-amber-700 dark:text-amber-300"
        >
          <UIcon
            name="i-lucide-clock"
            class="size-3"
          />
          Triggered {{ timeAgo }}
        </span>
      </div>
    </div>

    <!-- Actions -->
    <div class="flex items-center gap-2 shrink-0">
      <USwitch
        :model-value="rule.is_active"
        :aria-label="`${rule.name}: on`"
        @update:model-value="$emit('toggle')"
      />
      <UButton
        :to="`/alerts/${rule.id}`"
        icon="i-lucide-pencil"
        color="neutral"
        variant="ghost"
        size="xs"
        :aria-label="`Edit ${rule.name}`"
      />
      <UButton
        v-if="!inAgent"
        :aria-label="`Delete ${rule.name}`"
        icon="i-lucide-trash-2"
        color="error"
        variant="ghost"
        size="xs"
        @click="$emit('delete')"
      />
    </div>
  </div>
</template>
