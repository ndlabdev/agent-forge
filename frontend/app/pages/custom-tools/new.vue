<script setup lang="ts">
import type { CustomToolCreate, CustomToolUpdate } from '~/types/custom-tool'
import { useCreateCustomToolMutation } from '~/queries/useCustomTools'
import { useUserQuery } from '~/queries/useUser'

definePageMeta({ middleware: 'auth' })

const { data: userData } = useUserQuery()
const userTier = computed(() => userData.value?.data?.tier ?? 'free')
const tierBlocked = computed(() => userTier.value === 'free')

const toast = useToast()
const createTool = useCreateCustomToolMutation()

async function onCreate(data: CustomToolCreate | CustomToolUpdate) {
  try {
    await createTool.mutateAsync(data as CustomToolCreate)
    toast.add({ title: 'Custom tool created', color: 'success' })
    await navigateTo('/custom-tools')
  } catch (err: unknown) {
    const msg = getErrorMessage(err, 'Failed to create custom tool.')
    toast.add({ title: 'Error', description: msg, color: 'error' })
  }
}
</script>

<template>
  <UDashboardPanel id="custom-tools-new">
    <template #header>
      <UDashboardNavbar title="New Custom Tool">
        <template #leading>
          <UDashboardSidebarCollapse />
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
            Create custom HTTP-based tools for your agents.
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
        <UButton
          to="/custom-tools"
          icon="i-lucide-arrow-left"
          color="neutral"
          variant="ghost"
          size="sm"
          class="mb-4"
        >
          Back to tools
        </UButton>

        <CustomToolForm
          :loading="createTool.isPending.value"
          @submit="onCreate"
        />
      </div>
    </template>
  </UDashboardPanel>
</template>
