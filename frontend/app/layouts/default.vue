<script setup lang="ts">
import type { NavigationMenuItem } from '@nuxt/ui'

const open = ref(false)

const links = [[{
  label: 'Dashboard',
  icon: 'i-lucide-house',
  to: '/',
  onSelect: () => {
    open.value = false
  }
}, {
  label: 'Agents',
  icon: 'i-lucide-bot',
  to: '/agents',
  onSelect: () => {
    open.value = false
  }
}, {
  label: 'Runs',
  icon: 'i-lucide-play-circle',
  to: '/runs',
  onSelect: () => {
    open.value = false
  }
}, {
  label: 'Workflows',
  icon: 'i-lucide-git-branch',
  to: '/workflows',
  onSelect: () => {
    open.value = false
  }
}, {
  label: 'Marketplace',
  icon: 'i-lucide-store',
  to: '/marketplace',
  onSelect: () => {
    open.value = false
  }
}, {
  label: 'Analytics',
  icon: 'i-lucide-bar-chart-2',
  to: '/analytics',
  onSelect: () => {
    open.value = false
  }
}, {
  label: 'Notifications',
  icon: 'i-lucide-bell',
  to: '/notifications',
  onSelect: () => {
    open.value = false
  }
}], [{
  label: 'Settings',
  icon: 'i-lucide-settings',
  to: '/settings',
  onSelect: () => {
    open.value = false
  }
}]] satisfies NavigationMenuItem[][]

const groups = computed(() => [{
  id: 'links',
  label: 'Go to',
  items: links.flat()
}])
</script>

<template>
  <UDashboardGroup unit="rem">
    <UDashboardSidebar
      id="default"
      v-model:open="open"
      collapsible
      resizable
      class="bg-elevated/25"
      :ui="{ footer: 'lg:border-t lg:border-default' }"
    >
      <template #header="{ collapsed }">
        <div class="flex items-center gap-2.5 w-full">
          <div
            class="flex items-center justify-center w-8 h-8 rounded-lg bg-primary-600 text-white shrink-0"
          >
            <UIcon
              name="i-lucide-zap"
              class="w-4.5 h-4.5"
            />
          </div>
          <span
            v-if="!collapsed"
            class="text-base font-bold tracking-tight"
          >
            AgentForge
          </span>
          <div
            v-if="!collapsed"
            class="ml-auto"
          >
            <NotificationBell />
          </div>
        </div>
      </template>

      <template #default="{ collapsed }">
        <UDashboardSearchButton
          :collapsed="collapsed"
          class="bg-transparent ring-default"
        />

        <div
          v-if="!collapsed"
          class="px-3 py-2"
        >
          <BillingCreditBalance />
        </div>

        <UNavigationMenu
          :collapsed="collapsed"
          :items="links[0]"
          orientation="vertical"
          tooltip
        />

        <UNavigationMenu
          :collapsed="collapsed"
          :items="links[1]"
          orientation="vertical"
          tooltip
          class="mt-auto"
        />
      </template>

      <template #footer="{ collapsed }">
        <UserMenu :collapsed="collapsed" />
      </template>
    </UDashboardSidebar>

    <UDashboardSearch :groups="groups" />

    <div class="flex flex-col flex-1 min-w-0 overflow-hidden">
      <CommonVerificationBanner />
      <div class="flex-1 overflow-auto">
        <slot />
      </div>
    </div>
  </UDashboardGroup>
</template>
