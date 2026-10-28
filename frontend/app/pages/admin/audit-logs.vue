<script setup lang="ts">
definePageMeta({ layout: 'admin', middleware: 'admin' })

const tabs = [
  { label: 'User Events', value: 'user-events', icon: 'i-lucide-users' },
  { label: 'Admin Actions', value: 'admin-actions', icon: 'i-lucide-shield' }
]

const activeTab = ref('user-events')
</script>

<template>
  <UDashboardPanel id="admin-audit-logs">
    <template #header>
      <UDashboardNavbar title="Audit Logs">
        <template #leading>
          <UDashboardSidebarCollapse />
        </template>
      </UDashboardNavbar>
    </template>

    <template #body>
      <div class="primary-aa space-y-6">
        <UTabs
          v-model="activeTab"
          :items="tabs"
          variant="link"
        />

        <AdminUserEventsLog v-if="activeTab === 'user-events'" />
        <AdminActionsLog v-else />
      </div>
    </template>
  </UDashboardPanel>
</template>
