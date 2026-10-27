<script setup lang="ts">
definePageMeta({ middleware: 'auth' })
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
      <div class="max-w-2xl space-y-3">
        <p class="text-sm text-toned">
          Your own credits. These are also on the <NuxtLink
            to="/alerts#credits"
            class="underline"
          >Alerts page</NuxtLink>, with the rules on your agents.
        </p>
        <AlertCreditAlerts />
      </div>
    </template>
  </UDashboardPanel>
</template>
