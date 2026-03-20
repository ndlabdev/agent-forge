<script setup lang="ts">
import type { AlertRuleCreate, AlertRuleUpdate, AlertRuleOut } from '~/types/alert'
import { alertRuleSchema, type AlertRuleForm } from '~/validations/alert'
import { ALERT_METRIC_OPTIONS, ALERT_OPERATOR_OPTIONS } from '~/utils/constants'

const props = defineProps<{
  initial?: Partial<AlertRuleOut>
  loading?: boolean
  isEdit?: boolean
}>()

const emit = defineEmits<{
  submit: [data: AlertRuleCreate | AlertRuleUpdate]
}>()

const form = reactive<AlertRuleForm>({
  name: props.initial?.name ?? '',
  agent_id: props.initial?.agent_id ?? null,
  metric: props.initial?.metric ?? 'error_rate',
  operator: props.initial?.operator ?? 'gt',
  threshold: props.initial?.threshold ?? 50,
  window_minutes: props.initial?.window_minutes ?? 60,
  cooldown_minutes: props.initial?.cooldown_minutes ?? 60,
  channel_in_app: props.initial?.channel_in_app ?? true,
  channel_email: props.initial?.channel_email ?? false
})

const agentId = computed({
  get: () => form.agent_id ?? '',
  set: (val: string) => { form.agent_id = val || null }
})

const thresholdHint = computed(() => {
  switch (form.metric) {
    case 'error_rate': return 'Percentage (0-100)'
    case 'cost_per_day': return 'Dollar amount'
    case 'avg_duration': return 'Milliseconds'
    case 'consecutive_failures': return 'Number of failures in a row'
    case 'run_count': return 'Number of runs in window'
    default: return ''
  }
})

function onSubmit() {
  const data = {
    name: form.name,
    agent_id: form.agent_id,
    metric: form.metric,
    operator: form.operator,
    threshold: form.threshold,
    window_minutes: form.window_minutes,
    cooldown_minutes: form.cooldown_minutes,
    channel_in_app: form.channel_in_app,
    channel_email: form.channel_email
  }
  emit('submit', data)
}
</script>

<template>
  <UForm
    :schema="alertRuleSchema"
    :state="form"
    class="space-y-8"
    @submit="onSubmit"
  >
    <UAlert
      icon="i-lucide-info"
      color="info"
      variant="subtle"
      title="How alerts work"
      description="Alert rules are evaluated every 2 minutes. When a metric crosses your threshold, you'll receive a notification via your chosen channels. The cooldown period prevents repeated alerts for the same issue."
    />

    <!-- Basic Info -->
    <div class="rounded-xl border border-default bg-default overflow-hidden">
      <div class="px-5 py-3.5 border-b border-default">
        <h3 class="text-sm font-semibold">
          Rule Configuration
        </h3>
        <p class="text-xs text-muted mt-0.5">
          Basic settings for this alert rule.
        </p>
      </div>
      <div class="p-5 space-y-5">
        <UFormField
          label="Rule Name"
          name="name"
          required
        >
          <UInput
            v-model="form.name"
            placeholder="e.g. High error rate on My Agent"
            class="w-full"
          />
        </UFormField>

        <UFormField
          label="Agent"
          name="agent_id"
          description="Leave empty to monitor all agents."
        >
          <AgentSelectMenu
            v-model="agentId"
            :default-label="initial?.agent_name ?? undefined"
            placeholder="All Agents"
            class="w-full"
          />
        </UFormField>
      </div>
    </div>

    <!-- Condition -->
    <div class="rounded-xl border border-default bg-default overflow-hidden">
      <div class="px-5 py-3.5 border-b border-default">
        <h3 class="text-sm font-semibold">
          Trigger Condition
        </h3>
        <p class="text-xs text-muted mt-0.5">
          Define when this rule should trigger an alert.
        </p>
      </div>
      <div class="p-5 space-y-5">
        <div class="grid grid-cols-1 sm:grid-cols-3 gap-4">
          <UFormField
            label="Metric"
            name="metric"
            required
          >
            <USelect
              v-model="form.metric"
              :items="ALERT_METRIC_OPTIONS"
              value-key="value"
              label-key="label"
              class="w-full"
            />
          </UFormField>

          <UFormField
            label="Operator"
            name="operator"
            required
          >
            <USelect
              v-model="form.operator"
              :items="ALERT_OPERATOR_OPTIONS"
              value-key="value"
              label-key="label"
              class="w-full"
            />
          </UFormField>

          <UFormField
            label="Threshold"
            name="threshold"
            required
            :description="thresholdHint"
          >
            <UInput
              v-model.number="form.threshold"
              type="number"
              step="any"
              min="0.01"
              class="w-full"
            />
          </UFormField>
        </div>

        <div class="grid grid-cols-1 sm:grid-cols-2 gap-4">
          <UFormField
            label="Evaluation Window"
            name="window_minutes"
            description="Time window in minutes (5 min - 24 hours)."
          >
            <UInput
              v-model.number="form.window_minutes"
              type="number"
              min="5"
              max="1440"
              class="w-full"
            />
          </UFormField>

          <UFormField
            label="Cooldown Period"
            name="cooldown_minutes"
            description="Wait time before re-alerting (5 min - 24 hours)."
          >
            <UInput
              v-model.number="form.cooldown_minutes"
              type="number"
              min="5"
              max="1440"
              class="w-full"
            />
          </UFormField>
        </div>
      </div>
    </div>

    <!-- Channels -->
    <div class="rounded-xl border border-default bg-default overflow-hidden">
      <div class="px-5 py-3.5 border-b border-default">
        <h3 class="text-sm font-semibold">
          Notification Channels
        </h3>
        <p class="text-xs text-muted mt-0.5">
          Choose how you want to be notified.
        </p>
      </div>
      <div class="divide-y divide-default">
        <div class="flex items-center justify-between px-5 py-4">
          <div class="flex items-center gap-3.5">
            <div class="flex items-center justify-center size-10 rounded-xl bg-primary-100 dark:bg-primary-900/30">
              <UIcon
                name="i-lucide-bell"
                class="size-5 text-primary-600 dark:text-primary-400"
              />
            </div>
            <div>
              <p class="text-sm font-medium">
                In-App Notification
              </p>
              <p class="text-xs text-muted mt-0.5">
                Show in notification center
              </p>
            </div>
          </div>
          <USwitch v-model="form.channel_in_app" />
        </div>

        <div class="flex items-center justify-between px-5 py-4">
          <div class="flex items-center gap-3.5">
            <div class="flex items-center justify-center size-10 rounded-xl bg-violet-100 dark:bg-violet-900/30">
              <UIcon
                name="i-lucide-mail"
                class="size-5 text-violet-600 dark:text-violet-400"
              />
            </div>
            <div>
              <p class="text-sm font-medium">
                Email Notification
              </p>
              <p class="text-xs text-muted mt-0.5">
                Send email when triggered
              </p>
            </div>
          </div>
          <USwitch v-model="form.channel_email" />
        </div>
      </div>
    </div>

    <!-- Actions -->
    <div class="flex justify-end gap-3">
      <UButton
        color="neutral"
        variant="outline"
        @click="$router.back()"
      >
        Cancel
      </UButton>
      <UButton
        type="submit"
        :loading="loading"
      >
        {{ isEdit ? 'Save Changes' : 'Create Rule' }}
      </UButton>
    </div>
  </UForm>
</template>
