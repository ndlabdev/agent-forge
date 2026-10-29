<script setup lang="ts">
import { useApprovalsQuery, useDecideApprovalMutation } from '~/queries/useApprovals'
import { getErrorCode, getErrorMessage } from '~/utils/error'

definePageMeta({ middleware: 'auth' })

const toast = useToast()
const { data, isLoading } = useApprovalsQuery()
const decideMutation = useDecideApprovalMutation()

const approvals = computed(() => data.value?.data ?? [])
const decidingId = ref<string | null>(null)

async function handleDecide(id: string, action: 'approve' | 'reject', comment?: string) {
  decidingId.value = id
  try {
    await decideMutation.mutateAsync({ id, action, comment })
    toast.add({ title: action === 'approve' ? 'Approved' : 'Rejected', color: 'success' })
  } catch (err: unknown) {
    const code = getErrorCode(err)
    toast.add({
      title: code === 'APPROVAL_EXPIRED' ? 'Expired' : code === 'ALREADY_DECIDED' ? 'Already decided' : 'Error',
      description: getErrorMessage(err),
      color: code === 'APPROVAL_EXPIRED' || code === 'ALREADY_DECIDED' ? 'warning' : 'error'
    })
  } finally {
    decidingId.value = null
  }
}
</script>

<template>
  <UDashboardPanel id="approvals">
    <template #header>
      <AppNavbar title="Approvals">
        <template #leading>
          <UDashboardSidebarCollapse />
        </template>
      </AppNavbar>
    </template>

    <template #body>
      <div class="max-w-3xl space-y-4">
        <div
          v-if="isLoading"
          class="space-y-3"
        >
          <USkeleton class="h-32 rounded-xl" />
          <USkeleton class="h-32 rounded-xl" />
        </div>

        <template v-else-if="approvals.length">
          <ApprovalCard
            v-for="approval in approvals"
            :key="approval.id"
            :approval="approval"
            :loading="decidingId === approval.id"
            @approve="handleDecide(approval.id, 'approve')"
            @reject="handleDecide(approval.id, 'reject', $event)"
          />
        </template>

        <div
          v-else
          class="rounded-xl border border-dashed border-default p-8 sm:p-12 text-center"
        >
          <div class="flex items-center justify-center size-12 rounded-xl bg-muted/50 mx-auto">
            <UIcon
              name="i-lucide-shield-check"
              class="size-6 text-muted"
            />
          </div>
          <p class="text-sm font-medium mt-4">
            No pending approvals
          </p>
          <p class="text-xs text-muted mt-1">
            When an agent needs permission to use a sensitive tool, it will appear here.
          </p>
        </div>
      </div>
    </template>
  </UDashboardPanel>
</template>
