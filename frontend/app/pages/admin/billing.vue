<script setup lang="ts">
import { useAdminAdjustCreditsMutation } from '~/queries/useAdmin'
import { getErrorMessage } from '~/utils/error'

definePageMeta({ layout: 'admin', middleware: 'admin' })

const toast = useToast()
const { mutateAsync: adjustCredits, isPending } = useAdminAdjustCreditsMutation()

const form = reactive({
  user_id: '',
  amount: 0,
  reason: ''
})

async function onSubmit() {
  if (!form.user_id || !form.amount || !form.reason) {
    toast.add({ title: 'All fields required', color: 'error' })
    return
  }

  try {
    const result = await adjustCredits({
      user_id: form.user_id,
      amount: form.amount,
      reason: form.reason
    })
    toast.add({ title: result.message, color: 'success' })
    form.user_id = ''
    form.amount = 0
    form.reason = ''
  } catch (err: unknown) {
    toast.add({ title: 'Failed', description: getErrorMessage(err), color: 'error' })
  }
}
</script>

<template>
  <UDashboardPanel id="admin-billing">
    <template #header>
      <UDashboardNavbar title="Billing & Credits">
        <template #leading>
          <UDashboardSidebarCollapse />
        </template>
      </UDashboardNavbar>
    </template>

    <template #body>
      <div class="max-w-2xl space-y-6">
        <!-- Credit Adjustment -->
        <section class="space-y-3">
          <div class="px-1">
            <h2 class="text-sm font-semibold">
              Credit Adjustment
            </h2>
            <p class="text-xs text-muted mt-0.5">
              Manually add or deduct credits for a user
            </p>
          </div>

          <div class="rounded-xl border border-default bg-default p-5 space-y-4">
            <UFormField
              label="User ID"
              name="user_id"
              required
            >
              <UInput
                v-model="form.user_id"
                placeholder="Enter user ID"
                size="sm"
                class="w-full"
              />
            </UFormField>

            <UFormField
              label="Amount"
              name="amount"
              required
            >
              <UInput
                v-model.number="form.amount"
                type="number"
                placeholder="Positive to add, negative to deduct"
                size="sm"
                class="w-full"
              />
            </UFormField>

            <UFormField
              label="Reason"
              name="reason"
              required
            >
              <UTextarea
                v-model="form.reason"
                placeholder="Reason for adjustment (required for audit trail)"
                :rows="2"
                size="sm"
                class="w-full"
              />
            </UFormField>

            <UButton
              label="Apply Adjustment"
              icon="i-lucide-coins"
              size="sm"
              :loading="isPending"
              @click="onSubmit"
            />
          </div>
        </section>
      </div>
    </template>
  </UDashboardPanel>
</template>
