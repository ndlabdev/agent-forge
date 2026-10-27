<script setup lang="ts">
import type { UsageAlertUpdate } from '~/types/usage-alert'
import { useUpdateUsageAlertMutation, useUsageAlertQuery } from '~/queries/useUsageAlerts'
import { getErrorMessage } from '~/utils/error'

/** Your own credits (docs/ALERTS_PLAN.md Q4): low balance, and a monthly
 * budget that stops runs — on the Alerts page and in Settings. */
const toast = useToast()
const { data, isLoading } = useUsageAlertQuery()
const save = useUpdateUsageAlertMutation()
const current = computed(() => data.value?.data)

const form = reactive<UsageAlertUpdate>({
  low_credit_enabled: true, low_credit_threshold: 20, monthly_budget_enabled: false,
  monthly_budget_limit: 0, alert_in_app: true, alert_email: false
})
watch(current, (v) => {
  if (v) {
    Object.assign(form, {
      low_credit_enabled: v.low_credit_enabled, low_credit_threshold: v.low_credit_threshold,
      monthly_budget_enabled: v.monthly_budget_enabled, monthly_budget_limit: v.monthly_budget_limit,
      alert_in_app: v.alert_in_app, alert_email: v.alert_email
    })
  }
}, { immediate: true })

const spent = computed(() => current.value?.monthly_spending ?? 0)
const share = computed(() => form.monthly_budget_enabled && form.monthly_budget_limit > 0
  ? Math.min(100, Math.round(spent.value * 100 / form.monthly_budget_limit))
  : null)
const changed = computed(() => !!current.value && (Object.keys(form) as (keyof UsageAlertUpdate)[])
  .some(k => form[k] !== current.value![k]))

async function onSave() {
  try {
    await save.mutateAsync({ ...form })
    toast.add({ title: 'Credit alerts saved', color: 'success' })
  } catch (err: unknown) {
    toast.add({ title: 'Couldn\'t save them', description: getErrorMessage(err, ''), color: 'error' })
  }
}
</script>

<template>
  <div
    class="rounded-xl border border-default divide-y divide-default"
    data-testid="credit-alerts"
  >
    <div
      v-if="isLoading"
      class="p-4 space-y-2"
    >
      <USkeleton class="h-5 w-2/3" />
      <USkeleton class="h-5 w-1/2" />
    </div>
    <template v-else>
      <div class="flex flex-wrap items-center gap-x-2.5 gap-y-2 px-4 py-3.5">
        <USwitch
          v-model="form.low_credit_enabled"
          aria-label="Low balance alert: on"
        />
        <span>Tell me when my credits drop to</span>
        <UInputNumber
          v-model="form.low_credit_threshold"
          :min="1"
          :max="10000"
          :step="5"
          :step-snapping="false"
          :disabled="!form.low_credit_enabled"
          aria-label="Credits"
          class="w-28"
        />
        <span>or below</span>
      </div>
      <div class="px-4 py-3.5 space-y-2.5">
        <div class="flex flex-wrap items-center gap-x-2.5 gap-y-2">
          <USwitch
            v-model="form.monthly_budget_enabled"
            aria-label="Monthly budget: on"
          />
          <span>Stop runs when this month's spending reaches</span>
          <UInputNumber
            v-model="form.monthly_budget_limit"
            :min="0"
            :max="100000"
            :step="50"
            :step-snapping="false"
            :disabled="!form.monthly_budget_enabled"
            aria-label="Monthly budget, in credits"
            class="w-32"
          />
          <span>credits</span>
        </div>
        <p class="text-sm text-toned">
          This month: {{ formatNumber(spent) }} credits spent<template v-if="share != null">
            — {{ share }}% of the budget. You're told at 80% and when it's reached.
          </template>
        </p>
        <UProgress
          v-if="share != null"
          :model-value="share"
          :color="share >= 100 ? 'error' : share >= 80 ? 'warning' : 'primary'"
          size="sm"
          class="max-w-md"
        />
      </div>
      <div class="flex flex-wrap items-center justify-between gap-3 px-4 py-3">
        <div class="flex flex-wrap items-center gap-x-5 gap-y-2">
          <span class="text-sm text-toned">How</span>
          <UCheckbox
            v-model="form.alert_in_app"
            label="In the app"
          />
          <UCheckbox
            v-model="form.alert_email"
            label="By email"
          />
        </div>
        <UButton
          :disabled="!changed"
          :loading="save.isPending.value"
          label="Save"
          size="sm"
          class="primary-aa"
          @click="onSave"
        />
      </div>
    </template>
  </div>
</template>
