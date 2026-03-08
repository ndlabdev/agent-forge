<script setup lang="ts">
import type { NavigationMenuItem } from '@nuxt/ui'

const open = ref(false)

const mainLinks: NavigationMenuItem[] = [{
  label: 'Dashboard',
  icon: 'i-lucide-house',
  to: '/',
  onSelect: () => { open.value = false }
}, {
  label: 'Agents',
  icon: 'i-lucide-bot',
  to: '/agents',
  onSelect: () => { open.value = false }
}, {
  label: 'Runs',
  icon: 'i-lucide-play-circle',
  to: '/runs',
  onSelect: () => { open.value = false }
}, {
  label: 'Workflows',
  icon: 'i-lucide-git-branch',
  to: '/workflows',
  onSelect: () => { open.value = false }
}, {
  label: 'Marketplace',
  icon: 'i-lucide-store',
  to: '/marketplace',
  onSelect: () => { open.value = false }
}, {
  label: 'Analytics',
  icon: 'i-lucide-bar-chart-2',
  to: '/analytics',
  onSelect: () => { open.value = false }
}]

const bottomLinks: NavigationMenuItem[] = [{
  label: 'Notifications',
  icon: 'i-lucide-bell',
  to: '/notifications',
  onSelect: () => { open.value = false }
}, {
  label: 'Settings',
  icon: 'i-lucide-settings',
  to: '/settings',
  onSelect: () => { open.value = false }
}]

const searchGroups = computed(() => [{
  id: 'links',
  label: 'Go to',
  items: [...mainLinks, ...bottomLinks] as { label: string, icon: string, to: string }[]
}])
</script>

<template>
  <UDashboardGroup unit="rem">
    <UDashboardSidebar
      id="default"
      v-model:open="open"
      collapsible
      resizable
      :ui="{
        footer: 'lg:border-t lg:border-default'
      }"
    >
      <template #header="{ collapsed }">
        <NuxtLink
          to="/"
          class="w-full"
        >
          <AppLogo :hide-text="collapsed" />
        </NuxtLink>
      </template>

      <template #default="{ collapsed }">
        <UDashboardSearchButton
          :collapsed="collapsed"
          class="bg-transparent ring-default"
        />

        <UNavigationMenu
          :collapsed="collapsed"
          :items="mainLinks"
          orientation="vertical"
          tooltip
        />

        <UNavigationMenu
          :collapsed="collapsed"
          :items="bottomLinks"
          orientation="vertical"
          tooltip
          class="mt-auto"
        />
      </template>

      <template #footer="{ collapsed }">
        <UserMenu :collapsed="collapsed" />
      </template>
    </UDashboardSidebar>

    <UDashboardSearch :groups="searchGroups" />

    <div class="flex flex-col flex-1 min-w-0 overflow-hidden">
      <CommonVerificationBanner />
      <div class="flex-1 overflow-auto">
        <slot />
      </div>
    </div>
  </UDashboardGroup>
</template>
