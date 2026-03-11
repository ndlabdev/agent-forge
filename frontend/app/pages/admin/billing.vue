<script setup lang="ts">
definePageMeta({ layout: 'admin', middleware: 'admin' })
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
      <div class="space-y-8">
        <!-- Credit Adjustment -->
        <AdminCreditAdjustForm />

        <!-- Recent Transactions -->
        <AdminTransactionTable />
      </div>
    </template>
  </UDashboardPanel>
</template>
