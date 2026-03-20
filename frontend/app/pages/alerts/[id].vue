<script setup lang="ts">
import type { AlertRuleUpdate, AlertRuleCreate } from '~/types/alert'
import { useAlertRuleDetailQuery, useUpdateAlertRuleMutation, useDeleteAlertRuleMutation } from '~/queries/useAlerts'

definePageMeta({ middleware: 'auth' })

const route = useRoute()
const id = computed(() => route.params.id as string)
const toast = useToast()
const router = useRouter()

const { data: ruleData, isLoading, isError } = useAlertRuleDetailQuery(id)

const rule = computed(() => ruleData.value?.data ?? null)

const updateRule = useUpdateAlertRuleMutation()
const deleteRule = useDeleteAlertRuleMutation()

const showDelete = ref(false)

async function onSubmit(data: AlertRuleCreate | AlertRuleUpdate) {
  try {
    await updateRule.mutateAsync({ id: id.value, data: data as AlertRuleUpdate })
    toast.add({ title: 'Alert rule updated', color: 'success' })
  } catch (err: unknown) {
    const msg = getErrorMessage(err, 'Failed to update rule.')
    toast.add({ title: 'Error', description: msg, color: 'error' })
  }
}

async function onDelete() {
  try {
    await deleteRule.mutateAsync(id.value)
    toast.add({ title: 'Alert rule deleted', color: 'success' })
    await router.push('/alerts')
  } catch (err: unknown) {
    const msg = getErrorMessage(err, 'Failed to delete rule.')
    toast.add({ title: 'Error', description: msg, color: 'error' })
  }
}
</script>

<template>
  <UDashboardPanel id="alert-edit">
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
            <span class="text-sm font-semibold truncate max-w-48 sm:max-w-none">
              {{ rule?.name ?? 'Edit Alert Rule' }}
            </span>
          </div>
        </template>
        <template #right>
          <UButton
            icon="i-lucide-trash-2"
            color="error"
            variant="ghost"
            size="xs"
            @click="showDelete = true"
          />
        </template>
      </UDashboardNavbar>
    </template>

    <template #body>
      <div
        v-if="isLoading"
        class="space-y-4"
      >
        <USkeleton class="h-96 rounded-lg" />
      </div>

      <UEmpty
        v-else-if="isError"
        icon="i-lucide-shield-off"
        title="Rule not found"
        description="This alert rule may have been deleted."
        :actions="[
          { label: 'Back to Alerts', to: '/alerts', icon: 'i-lucide-arrow-left', color: 'neutral' as const, variant: 'outline' as const }
        ]"
      />

      <div
        v-else-if="rule"
        class="max-w-2xl"
      >
        <AlertForm
          :initial="rule"
          :loading="updateRule.isPending.value"
          is-edit
          @submit="onSubmit"
        />
      </div>

      <!-- Delete confirmation -->
      <CommonConfirmModal
        :open="showDelete"
        title="Delete Alert Rule"
        description="Are you sure? This will permanently delete this rule and all its history."
        confirm-label="Delete"
        confirm-color="error"
        :loading="deleteRule.isPending.value"
        @close="showDelete = false"
        @confirm="onDelete"
      />
    </template>
  </UDashboardPanel>
</template>
