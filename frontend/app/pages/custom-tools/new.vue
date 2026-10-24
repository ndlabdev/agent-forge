<script setup lang="ts">
import type { CustomToolOut } from '~/types/custom-tool'

definePageMeta({ middleware: 'auth' })

const { data: userData } = useUserQuery()
const tierBlocked = computed(() => (userData.value?.data?.tier ?? 'free') === 'free')

async function onSaved(tool: CustomToolOut) {
  await navigateTo(`/custom-tools/${tool.id}`)
}
</script>

<template>
  <UDashboardPanel id="custom-tools-new">
    <template #header>
      <UDashboardNavbar title="New custom tool">
        <template #leading>
          <UDashboardSidebarCollapse />
        </template>
      </UDashboardNavbar>
    </template>
    <template #body>
      <div class="primary-aa space-y-4">
        <UButton
          to="/custom-tools"
          icon="i-lucide-arrow-left"
          color="neutral"
          variant="ghost"
          size="sm"
          label="Custom Tools"
          class="-ml-2"
        />
        <div
          v-if="tierBlocked"
          class="rounded-xl border border-default bg-muted/20 p-8 text-center space-y-3"
        >
          <p class="text-sm font-semibold">
            Custom tools come with Pro
          </p>
          <UButton
            to="/settings/billing"
            size="sm"
            label="View plans"
          />
        </div>
        <CustomToolEditor
          v-else
          @saved="onSaved"
        />
      </div>
    </template>
  </UDashboardPanel>
</template>
