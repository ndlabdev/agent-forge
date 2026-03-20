<script setup lang="ts">
import type { AlertRuleCreate, AlertRuleUpdate } from '~/types/alert'
import { useCreateAlertRuleMutation } from '~/queries/useAlerts'

definePageMeta({ middleware: 'auth' })

const toast = useToast()
const router = useRouter()
const createRule = useCreateAlertRuleMutation()

async function onSubmit(data: AlertRuleCreate | AlertRuleUpdate) {
  try {
    await createRule.mutateAsync(data as AlertRuleCreate)
    toast.add({ title: 'Alert rule created', color: 'success' })
    await router.push('/alerts')
  } catch (err: unknown) {
    const msg = getErrorMessage(err, 'Failed to create alert rule.')
    toast.add({ title: 'Error', description: msg, color: 'error' })
  }
}
</script>

<template>
  <UDashboardPanel id="alert-new">
    <template #header>
      <UDashboardNavbar>
        <template #leading>
          <UDashboardSidebarCollapse />
        </template>
        <template #title>
          <div class="flex items-center gap-2.5">
            <UButton
              to="/alerts"
              icon="i-lucide-arrow-left"
              color="neutral"
              variant="ghost"
              size="xs"
            />
            <USeparator
              orientation="vertical"
              class="h-4"
            />
            <span class="text-sm font-semibold">New Alert Rule</span>
          </div>
        </template>
      </UDashboardNavbar>
    </template>

    <template #body>
      <div class="max-w-2xl">
        <AlertForm
          :loading="createRule.isPending.value"
          @submit="onSubmit"
        />
      </div>
    </template>
  </UDashboardPanel>
</template>
