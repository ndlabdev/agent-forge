<script setup lang="ts">
import type { NavigationMenuItem } from '@nuxt/ui'

const open = ref(false)

const mainLinks: NavigationMenuItem[] = [{
  label: 'Overview',
  icon: 'i-lucide-layout-dashboard',
  to: '/admin',
  onSelect: () => { open.value = false }
}, {
  label: 'Users',
  icon: 'i-lucide-users',
  to: '/admin/users',
  onSelect: () => { open.value = false }
}, {
  label: 'Agents',
  icon: 'i-lucide-bot',
  to: '/admin/agents',
  onSelect: () => { open.value = false }
}, {
  label: 'Runs',
  icon: 'i-lucide-play-circle',
  to: '/admin/runs',
  onSelect: () => { open.value = false }
}, {
  label: 'Organizations',
  icon: 'i-lucide-building-2',
  to: '/admin/orgs',
  onSelect: () => { open.value = false }
}, {
  label: 'Tools',
  icon: 'i-lucide-wrench',
  to: '/admin/tools',
  onSelect: () => { open.value = false }
}, {
  label: 'Billing',
  icon: 'i-lucide-credit-card',
  to: '/admin/billing',
  onSelect: () => { open.value = false }
}, {
  label: 'Audit Logs',
  icon: 'i-lucide-shield',
  to: '/admin/audit-logs',
  onSelect: () => { open.value = false }
}]

const bottomLinks: NavigationMenuItem[] = [{
  label: 'Back to App',
  icon: 'i-lucide-arrow-left',
  to: '/',
  onSelect: () => { open.value = false }
}]
</script>

<template>
  <UDashboardGroup unit="rem">
    <UDashboardSidebar
      id="admin"
      v-model:open="open"
      collapsible
      resizable
      :ui="{
        footer: 'lg:border-t lg:border-default'
      }"
    >
      <template #header="{ collapsed }">
        <NuxtLink
          to="/admin"
          class="w-full"
        >
          <div class="flex items-center gap-2">
            <div class="flex items-center justify-center size-8 rounded-lg bg-amber-100 dark:bg-amber-900/30 shrink-0">
              <UIcon
                name="i-lucide-shield"
                class="size-4 text-amber-600 dark:text-amber-400"
              />
            </div>
            <span
              v-if="!collapsed"
              class="text-sm font-bold truncate"
            >
              Admin Panel
            </span>
          </div>
        </NuxtLink>
      </template>

      <template #default="{ collapsed }">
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

    <div class="flex flex-col flex-1 min-w-0 overflow-hidden">
      <div class="flex-1 overflow-auto">
        <slot />
      </div>
    </div>
  </UDashboardGroup>
</template>
