<script setup lang="ts">
import type { NavigationMenuItem } from '@nuxt/ui'
import { useUserQuery } from '~/queries/useUser'

const open = ref(false)

const { data: userData } = useUserQuery()
const isAdmin = computed(() => userData.value?.data?.is_admin ?? false)

// Real-time notification stream (bell updates instantly when a run finishes).
useNotificationStream()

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
  label: 'Knowledge Bases',
  icon: 'i-lucide-database',
  to: '/knowledge-bases',
  onSelect: () => { open.value = false }
}, {
  label: 'Custom Tools',
  icon: 'i-lucide-wrench',
  to: '/custom-tools',
  onSelect: () => { open.value = false }
}, {
  label: 'Prompt Library',
  icon: 'i-lucide-file-text',
  to: '/prompt-library',
  onSelect: () => { open.value = false }
}, {
  label: 'MCP Servers',
  icon: 'i-lucide-server',
  to: '/mcp-servers',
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
}, {
  label: 'Alerts',
  icon: 'i-lucide-shield-alert',
  to: '/alerts',
  onSelect: () => { open.value = false }
}, {
  label: 'Activity',
  icon: 'i-lucide-activity',
  to: '/activity',
  onSelect: () => { open.value = false }
}, {
  label: 'Developers',
  icon: 'i-lucide-terminal',
  to: '/developers',
  onSelect: () => { open.value = false }
}]

const bottomLinks = computed<NavigationMenuItem[]>(() => {
  const links: NavigationMenuItem[] = [{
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

  if (isAdmin.value) {
    links.push({
      label: 'Admin',
      icon: 'i-lucide-shield',
      to: '/admin',
      onSelect: () => { open.value = false }
    })
  }

  return links
})

const searchGroups = computed(() => [{
  id: 'links',
  label: 'Go to',
  items: [...mainLinks, ...bottomLinks.value] as { label: string, icon: string, to: string }[]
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
        <div
          class="flex flex-1 items-center gap-1 truncate"
          :class="collapsed ? 'flex-col py-1' : 'px-2 py-1.5'"
        >
          <UColorModeButton
            size="sm"
            variant="ghost"
            color="neutral"
          />
          <UserMenu
            :collapsed="collapsed"
            class="min-w-0"
            :class="collapsed ? '' : 'flex-1'"
          />
        </div>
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
