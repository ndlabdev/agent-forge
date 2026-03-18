<script setup lang="ts">
import type { CustomToolCreate, CustomToolUpdate } from '~/types/custom-tool'
import { useCreateCustomToolMutation } from '~/queries/useCustomTools'

definePageMeta({ middleware: 'auth' })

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
      <div class="max-w-2xl">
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
