<script setup lang="ts">
import type { AlertRuleCreate, AlertRuleUpdate } from '~/types/alert'
import { useAlertSummaryQuery, useCreateAlertRuleMutation } from '~/queries/useAlerts'

definePageMeta({ middleware: 'auth' })

// The plan of the space selected in the app (an organization's, in one).
const summaryQ = useAlertSummaryQuery()
const tierBlocked = computed(() => summaryQ.data.value?.data?.tier === 'free')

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
    toast.add({ title: 'Rule created', description: 'It is checked every 2 minutes.', color: 'success' })
    await router.push(backTo.value)
  } catch (err: unknown) {
    toast.add({ title: 'Couldn\'t create it', description: getErrorMessage(err, ''), color: 'error' })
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
            <span class="text-sm font-semibold">New rule</span>
          </div>
        </template>
      </UDashboardNavbar>
    </template>

    <template #body>
      <USkeleton
        v-if="summaryQ.isLoading.value || (fromAgent && fromAgentQ.isLoading.value)"
        class="h-96 rounded-xl max-w-5xl"
      />
      <UEmpty
        v-else-if="tierBlocked"
        icon="i-lucide-lock"
        title="Alerts on your agents come with Pro and Business"
        description="Hear when an agent keeps failing, slows down, spends too much or stops running."
        :actions="[{ label: 'See plans', to: '/settings/billing' }]"
      />
      <div
        v-else
        class="max-w-6xl"
      >
        <AlertForm
          :initial="initial"
          :loading="createRule.isPending.value"
          @submit="onSubmit"
        >
          <template #actions>
            <UButton
              :to="backTo"
              color="neutral"
              variant="outline"
              label="Cancel"
            />
          </template>
        </AlertForm>
      </div>
    </template>
  </UDashboardPanel>
</template>
