<script setup lang="ts">
import type { NavigationMenuItem } from '@nuxt/ui'
import { useUnreadCountQuery } from '~/queries/useNotifications'
import { useUpdateProfileMutation, useUserQuery } from '~/queries/useUser'
import { viewerTimeZone } from '~/queries/useActivity'

const open = ref(false)

const { data: userData } = useUserQuery()
const isAdmin = computed(() => userData.value?.data?.is_admin ?? false)

// No time zone yet: this browser's, once (docs/SETTINGS_PLAN.md S4). Emails go
// out at 9:00 in it; Settings › Preferences changes it.
const updateProfile = useUpdateProfileMutation()
const zoneSet = ref(false)
watch(() => userData.value?.data, (u) => {
  if (!u || u.timezone || zoneSet.value) return
  zoneSet.value = true
  const zone = viewerTimeZone()
  if (zone && zone !== 'UTC') updateProfile.mutate({ timezone: zone })
}, { immediate: true })

// Real-time notification stream (bell updates instantly when a run finishes).
useNotificationStream()

const route = useRoute()
function close() {
  open.value = false
}

// What people use every day stays at the top level; the things an agent is
// built from, and the reports, each sit behind one entry.
const LIBRARY = [
  { label: 'Knowledge Bases', icon: 'i-lucide-database', to: '/knowledge-bases' },
  { label: 'Prompt Library', icon: 'i-lucide-file-text', to: '/prompt-library' }
]
// Under Apps › Advanced; still found by search.
const ADVANCED = [
  { label: 'MCP Servers', icon: 'i-lucide-server', to: '/mcp-servers' },
  { label: 'Custom Tools', icon: 'i-lucide-wrench', to: '/custom-tools' }
]
const INSIGHTS = [
  { label: 'Analytics', icon: 'i-lucide-bar-chart-2', to: '/analytics' },
  { label: 'Activity', icon: 'i-lucide-activity', to: '/activity' },
  { label: 'Alerts', icon: 'i-lucide-shield-alert', to: '/alerts' }
]

function group(label: string, icon: string, children: { label: string, icon: string, to: string }[]): NavigationMenuItem {
  return {
    label,
    icon,
    // Open on the section you are in; otherwise closed until asked for.
    defaultOpen: children.some(child => route.path.startsWith(child.to)),
    children: children.map(child => ({ ...child, onSelect: close }))
  }
}

const mainLinks = computed<NavigationMenuItem[]>(() => [
  { label: 'Dashboard', icon: 'i-lucide-house', to: '/dashboard', onSelect: close },
  { label: 'Agents', icon: 'i-lucide-bot', to: '/agents', onSelect: close },
  { label: 'Runs', icon: 'i-lucide-play-circle', to: '/runs', onSelect: close },
  // The apps agents work in (docs/CONNECTIONS_PLAN.md); MCP servers and custom
  // tools are under its "Advanced", and keep their own pages.
  {
    label: 'Apps', icon: 'i-lucide-blocks', to: '/apps', onSelect: close,
    active: ['/apps', '/mcp-servers', '/custom-tools'].some(p => route.path.startsWith(p))
  },
  group('Library', 'i-lucide-library', LIBRARY),
  { label: 'Gallery', icon: 'i-lucide-layout-grid', to: '/gallery', onSelect: close },
  group('Insights', 'i-lucide-chart-line', INSIGHTS),
  { label: 'Developers', icon: 'i-lucide-terminal', to: '/developers', onSelect: close }
])

const unreadQ = useUnreadCountQuery()
const unreadBadge = computed(() => {
  const d = unreadQ.data.value?.data
  if (!d?.count) return undefined
  // Neutral and solid: a count this small reads at AA only so (white on red doesn't).
  return { label: d.count > 99 ? '99+' : String(d.count), color: 'neutral' as const, variant: 'solid' as const }
})

const bottomLinks = computed<NavigationMenuItem[]>(() => {
  const links: NavigationMenuItem[] = [{
    label: 'Notifications',
    icon: 'i-lucide-bell',
    to: '/notifications',
    // What's unread (the bell says in red when some need you).
    badge: unreadBadge.value,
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
  // Every page, including the ones inside a group.
  items: [...mainLinks.value.flatMap(link => link.children ?? [link]), ...ADVANCED, ...bottomLinks.value] as { label: string, icon: string, to: string }[]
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
        <!-- The space shown and the bell are in every page's top bar (AppNavbar) -->
        <NuxtLink to="/dashboard">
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
          popover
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
      <!-- The page's own body scrolls, not this: its top bar (the space shown,
           the bell) stays in view, and what is sticky in a page sticks. -->
      <div class="flex flex-1 min-h-0 overflow-hidden [&>*]:min-h-0">
        <slot />
      </div>
    </div>
  </UDashboardGroup>
</template>
