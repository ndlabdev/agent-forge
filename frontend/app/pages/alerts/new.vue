<script setup lang="ts">
import type { AlertRuleCreate, AlertRuleUpdate } from '~/types/alert'
import { useCreateAlertRuleMutation } from '~/queries/useAlerts'
import { useUserQuery } from '~/queries/useUser'

definePageMeta({ middleware: 'auth' })

const { data: userData } = useUserQuery()
const userTier = computed(() => userData.value?.data?.tier ?? 'free')
const tierBlocked = computed(() => userTier.value === 'free')

const toast = useToast()
const router = useRouter()
const route = useRoute()
const createRule = useCreateAlertRuleMutation()

// From an agent's Alerts tab: that agent filled in, and back there after.
const fromAgent = computed(() => {
  const v = route.query.agent
  return typeof v === 'string' && /^[0-9a-f-]{36}$/i.test(v) ? v : null
})
const backTo = computed(() => fromAgent.value ? `/agents/${fromAgent.value}#notifications` : '/alerts')
const fromAgentQ = useAgentQuery(() => fromAgent.value ?? '', () => !!fromAgent.value)
const initial = computed(() => fromAgent.value
  ? { agent_id: fromAgent.value, agent_name: fromAgentQ.data.value?.data.name ?? null }
  : undefined)

async function onSubmit(data: AlertRuleCreate | AlertRuleUpdate) {
  try {
    await createRule.mutateAsync(data as AlertRuleCreate)
    toast.add({ title: 'Alert rule created', color: 'success' })
    await router.push(backTo.value)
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
              :to="backTo"
              icon="i-lucide-arrow-left"
              color="neutral"
              variant="ghost"
              size="xs"
              aria-label="Back"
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
      <div
        v-if="tierBlocked"
        class="flex flex-col items-center justify-center gap-3 rounded-xl border border-default bg-muted/20 p-8 text-center"
      >
        <UIcon
          name="i-lucide-lock"
          class="size-8 text-muted"
        />
        <div>
          <p class="text-sm font-semibold">
            Upgrade to Pro
          </p>
          <p class="text-xs text-muted mt-1">
            Set up monitoring rules to track agent performance and get alerts.
          </p>
        </div>
        <UButton
          to="/settings/billing"
          size="sm"
          color="primary"
        >
          View Plans
        </UButton>
      </div>
      <div
        v-else
        class="max-w-2xl"
      >
        <AlertForm
          :initial="initial"
          :loading="createRule.isPending.value"
          @submit="onSubmit"
        />
      </div>
    </template>
  </UDashboardPanel>
</template>
