<script setup lang="ts">
import type { UsageAlertUpdate } from '~/types/usage-alert'
import { usageAlertSchema } from '~/validations/usage-alert'
import { useUsageAlertQuery, useUpdateUsageAlertMutation } from '~/queries/useUsageAlerts'

definePageMeta({ middleware: 'auth' })

const toast = useToast()
const { data: alertData, isLoading } = useUsageAlertQuery()
const { mutateAsync: updateAlert, isPending } = useUpdateUsageAlertMutation()

const alert = computed(() => alertData.value?.data)

const form = reactive<UsageAlertUpdate>({
  low_credit_enabled: true,
  low_credit_threshold: 20,
  monthly_budget_enabled: false,
  monthly_budget_limit: 0,
  alert_in_app: true,
  alert_email: false
})

watch(alert, (val) => {
  if (!val) return
  Object.assign(form, {
    low_credit_enabled: val.low_credit_enabled,
    low_credit_threshold: val.low_credit_threshold,
    monthly_budget_enabled: val.monthly_budget_enabled,
    monthly_budget_limit: val.monthly_budget_limit,
    alert_in_app: val.alert_in_app,
    alert_email: val.alert_email
  })
}, { immediate: true })

const spendingPercent = computed(() => {
  if (!alert.value || !form.monthly_budget_enabled || form.monthly_budget_limit <= 0) return 0
  return Math.min((alert.value.monthly_spending / form.monthly_budget_limit) * 100, 100)
})

const spendingColor = computed(() => {
  if (spendingPercent.value >= 100) return 'error'
  if (spendingPercent.value >= 80) return 'warning'
  return 'primary'
})

const budgetLimitFormatted = computed(() => form.monthly_budget_limit.toLocaleString())
const spendingPercentRounded = computed(() => Math.round(spendingPercent.value))
const creditsRemaining = computed(() =>
  (form.monthly_budget_limit - (alert.value?.monthly_spending ?? 0)).toLocaleString()
)

async function onSubmit() {
  try {
    await updateAlert(form)
    toast.add({ title: 'Usage alert settings saved', color: 'success' })
  } catch (err: unknown) {
    const msg = getErrorMessage(err, 'Failed to save settings.')
    toast.add({ title: 'Error', description: msg, color: 'error' })
  }
}
</script>

<template>
  <UDashboardPanel id="usage-alerts-settings">
    <template #header>
      <UDashboardNavbar title="Usage Alerts">
        <template #leading>
          <UDashboardSidebarCollapse />
        </template>
        <template #right>
          <UButton
            to="/settings"
            icon="i-lucide-arrow-left"
            color="neutral"
            variant="ghost"
            size="sm"
          >
            Settings
          </UButton>
        </template>
      </UDashboardNavbar>
    </template>

    <template #body>
      <!-- Skeleton -->
      <div
        v-if="isLoading"
        class="space-y-6 max-w-2xl"
      >
        <USkeleton class="h-32 rounded-xl" />
        <USkeleton class="h-44 rounded-xl" />
        <USkeleton class="h-44 rounded-xl" />
        <USkeleton class="h-36 rounded-xl" />
      </div>

      <UForm
        v-else
        :schema="usageAlertSchema"
        :state="form"
        class="space-y-6 max-w-2xl"
        @submit="onSubmit"
      >
        <!-- Monthly Spending Overview -->
        <div
          v-if="alert"
          class="rounded-xl border border-default bg-default overflow-hidden"
        >
          <div class="h-1 bg-linear-to-r from-primary-400 to-primary-600" />
          <div class="px-5 py-5 sm:px-6">
            <div class="flex items-center gap-3 mb-4">
              <div class="flex items-center justify-center size-10 rounded-xl bg-primary-100 dark:bg-primary-900/30 shrink-0">
                <UIcon
                  name="i-lucide-activity"
                  class="size-5 text-primary-600 dark:text-primary-400"
                />
              </div>
              <div>
                <h3 class="text-sm font-semibold">
                  Current Month Spending
                </h3>
                <p class="text-xs text-muted mt-0.5">
                  Track your credit usage for this billing period
                </p>
              </div>
            </div>

            <div class="flex items-baseline gap-2">
              <span class="text-3xl font-extrabold tabular-nums tracking-tight">
                {{ alert.monthly_spending }}
              </span>
              <span class="text-sm text-muted">
                credits used
                <template v-if="form.monthly_budget_enabled && form.monthly_budget_limit > 0">
                  / {{ budgetLimitFormatted }} limit
                </template>
              </span>
            </div>

            <div
              v-if="form.monthly_budget_enabled && form.monthly_budget_limit > 0"
              class="mt-4 space-y-2"
            >
              <UProgress
                :value="spendingPercent"
                :color="spendingColor"
                size="sm"
              />
              <div class="flex items-center justify-between text-xs text-muted">
                <span>{{ spendingPercentRounded }}% of budget used</span>
                <span>{{ creditsRemaining }} credits remaining</span>
              </div>
            </div>
          </div>
        </div>

        <!-- Low Credit Alert -->
        <section class="space-y-3">
          <div class="px-1">
            <h2 class="text-sm font-semibold">
              Alert Rules
            </h2>
            <p class="text-xs text-muted mt-0.5">
              Configure when you want to be notified about credit usage
            </p>
          </div>

          <div class="rounded-xl border border-default bg-default overflow-hidden divide-y divide-default">
            <!-- Low Credit -->
            <div class="px-5 py-4">
              <div class="flex items-center justify-between gap-4">
                <div class="flex items-center gap-3.5">
                  <div class="flex items-center justify-center size-10 rounded-xl bg-amber-100 dark:bg-amber-900/30 shrink-0">
                    <UIcon
                      name="i-lucide-triangle-alert"
                      class="size-5 text-amber-600 dark:text-amber-400"
                    />
                  </div>
                  <div>
                    <p class="text-sm font-medium">
                      Low Credit Alert
                    </p>
                    <p class="text-xs text-muted mt-0.5">
                      Notify when your credit balance drops below a threshold
                    </p>
                  </div>
                </div>
                <USwitch v-model="form.low_credit_enabled" />
              </div>

              <div
                v-if="form.low_credit_enabled"
                class="mt-4 ml-13.5"
              >
                <UFormField
                  label="Credit threshold"
                  name="low_credit_threshold"
                  required
                >
                  <UInputNumber
                    v-model="form.low_credit_threshold"
                    :min="1"
                    :max="10000"
                    :step="5"
                    placeholder="20"
                    class="w-40"
                  />
                  <template #description>
                    Alert when balance drops to this many credits or below.
                  </template>
                </UFormField>
              </div>
            </div>

            <!-- Monthly Budget Cap -->
            <div class="px-5 py-4">
              <div class="flex items-center justify-between gap-4">
                <div class="flex items-center gap-3.5">
                  <div class="flex items-center justify-center size-10 rounded-xl bg-red-100 dark:bg-red-900/30 shrink-0">
                    <UIcon
                      name="i-lucide-shield-ban"
                      class="size-5 text-red-600 dark:text-red-400"
                    />
                  </div>
                  <div>
                    <p class="text-sm font-medium">
                      Monthly Budget Cap
                    </p>
                    <p class="text-xs text-muted mt-0.5">
                      Block runs when monthly spending exceeds a limit
                    </p>
                  </div>
                </div>
                <USwitch v-model="form.monthly_budget_enabled" />
              </div>

              <div
                v-if="form.monthly_budget_enabled"
                class="mt-4 ml-13.5"
              >
                <UFormField
                  label="Monthly credit limit"
                  name="monthly_budget_limit"
                  required
                >
                  <UInputNumber
                    v-model="form.monthly_budget_limit"
                    :min="0"
                    :max="100000"
                    :step="50"
                    placeholder="500"
                    class="w-40"
                  />
                  <template #description>
                    Runs will be blocked when total monthly spending exceeds this limit. Set to 0 for no limit.
                  </template>
                </UFormField>
              </div>
            </div>
          </div>
        </section>

        <!-- Alert Channels -->
        <section class="space-y-3">
          <div class="px-1">
            <h2 class="text-sm font-semibold">
              Delivery Channels
            </h2>
            <p class="text-xs text-muted mt-0.5">
              Choose how you want to receive alert notifications
            </p>
          </div>

          <div class="rounded-xl border border-default bg-default overflow-hidden divide-y divide-default">
            <div class="flex items-center justify-between gap-4 px-5 py-4">
              <div class="flex items-center gap-3.5">
                <div class="flex items-center justify-center size-10 rounded-xl bg-indigo-100 dark:bg-indigo-900/30 shrink-0">
                  <UIcon
                    name="i-lucide-bell"
                    class="size-5 text-indigo-600 dark:text-indigo-400"
                  />
                </div>
                <div>
                  <p class="text-sm font-medium">
                    In-app notifications
                  </p>
                  <p class="text-xs text-muted mt-0.5">
                    Show alerts in the notification bell
                  </p>
                </div>
              </div>
              <USwitch v-model="form.alert_in_app" />
            </div>

            <div class="flex items-center justify-between gap-4 px-5 py-4">
              <div class="flex items-center gap-3.5">
                <div class="flex items-center justify-center size-10 rounded-xl bg-emerald-100 dark:bg-emerald-900/30 shrink-0">
                  <UIcon
                    name="i-lucide-mail"
                    class="size-5 text-emerald-600 dark:text-emerald-400"
                  />
                </div>
                <div>
                  <p class="text-sm font-medium">
                    Email notifications
                  </p>
                  <p class="text-xs text-muted mt-0.5">
                    Send alerts to your registered email address
                  </p>
                </div>
              </div>
              <USwitch v-model="form.alert_email" />
            </div>
          </div>
        </section>

        <!-- Save -->
        <div class="flex justify-end">
          <UButton
            type="submit"
            icon="i-lucide-save"
            :loading="isPending"
          >
            Save Settings
          </UButton>
        </div>
      </UForm>
    </template>
  </UDashboardPanel>
</template>
