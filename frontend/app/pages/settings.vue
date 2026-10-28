<script setup lang="ts">
import { useSettingsSummaryQuery } from '~/queries/useSettings'

definePageMeta({ middleware: 'auth' })

// docs/SETTINGS_PLAN.md, direction A: one Settings, its own menu beside the
// page (lg up), the page on the right. On a phone /settings is the menu, and
// each page has "Settings /" in its title to go back. Every /settings/* URL
// is the same as before.
const route = useRoute()
const TITLES: Record<string, string> = {
  '/settings/profile': 'Profile',
  '/settings/security': 'Security',
  '/settings/notifications': 'Notifications',
  '/settings/preferences': 'Preferences',
  '/settings/billing': 'Plan & credits',
  '/settings/usage-alerts': 'Usage alerts',
  '/settings/organization': 'Organization',
  '/settings/organization-usage': 'Organization usage',
  '/settings/api-keys': 'Model provider keys',
  '/settings/secrets': 'Secrets',
  '/settings/observability': 'Trace export',
  '/settings/developer': 'Heedpilot API keys',
  '/settings/audit-log': 'Audit log'
}
const isMenu = computed(() => route.path.replace(/\/$/, '') === '/settings')
const title = computed(() => TITLES[route.path.replace(/\/$/, '')] ?? 'Settings')

const summaryQ = useSettingsSummaryQuery()
const summary = computed(() => summaryQ.data.value?.data)
// What changed on one page (a key added, 2FA on) shows in the menu on the next.
watch(() => route.path, () => summaryQ.refetch())
</script>

<template>
  <UDashboardPanel id="settings">
    <template #header>
      <AppNavbar>
        <template #leading>
          <UDashboardSidebarCollapse />
        </template>
        <template #title>
          <span class="flex items-center gap-1.5 min-w-0">
            <template v-if="!isMenu">
              <NuxtLink
                to="/settings"
                class="font-normal text-toned hover:text-default"
              >Settings</NuxtLink>
              <span
                class="text-toned"
                aria-hidden="true"
              >/</span>
            </template>
            <span class="truncate">{{ title }}</span>
          </span>
        </template>
      </AppNavbar>
    </template>

    <template #body>
      <div class="primary-aa flex gap-8 items-start">
        <aside class="hidden lg:block w-64 shrink-0 sticky top-0">
          <SettingsNav :summary="summary" />
        </aside>
        <div class="flex-1 min-w-0 max-w-5xl">
          <NuxtPage />
        </div>
      </div>
    </template>
  </UDashboardPanel>
</template>
