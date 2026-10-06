<script setup lang="ts">
const SETTING_GROUPS = Object.freeze([
  {
    title: 'Account',
    items: [
      { to: '/settings/profile', label: 'Profile', description: 'View and edit your profile information', icon: 'i-lucide-user' }
    ]
  },
  {
    title: 'Organization',
    items: [
      { to: '/settings/organization', label: 'Organization', description: 'Manage your team, members and invitations', icon: 'i-lucide-building-2' }
    ]
  },
  {
    title: 'Billing',
    items: [
      { to: '/settings/billing', label: 'Plans & Credits', description: 'Manage subscription and purchase credits', icon: 'i-lucide-credit-card' },
      { to: '/settings/usage-alerts', label: 'Usage Alerts', description: 'Credit alerts and monthly budget limits', icon: 'i-lucide-bell-ring' }
    ]
  },
  {
    title: 'Developer',
    items: [
      { to: '/settings/api-keys', label: 'API Keys', description: 'Bring your own LLM provider keys', icon: 'i-lucide-key-round' },
      { to: '/settings/developer', label: 'Platform API Keys', description: 'Generate keys for programmatic API access', icon: 'i-lucide-terminal' },
      { to: '/settings/observability', label: 'Observability', description: 'Send run traces to Langfuse, Grafana, Honeycomb or any OpenTelemetry backend', icon: 'i-lucide-activity' }
    ]
  },
  {
    title: 'Notifications',
    items: [
      { to: '/settings/notifications', label: 'Notifications', description: 'Email preferences and notification settings', icon: 'i-lucide-bell' }
    ]
  },
  {
    title: 'Security',
    items: [
      { to: '/settings/secrets', label: 'Secrets', description: 'Manage encrypted environment variables for tools', icon: 'i-lucide-lock-keyhole' },
      { to: '/settings/audit-log', label: 'Audit Log', description: 'View security events and account activity', icon: 'i-lucide-shield' }
    ]
  }
])
</script>

<template>
  <div
    v-for="group in SETTING_GROUPS"
    :key="group.title"
    class="space-y-2"
  >
    <h2 class="text-xs font-semibold uppercase tracking-wider text-muted px-1">
      {{ group.title }}
    </h2>
    <div class="rounded-xl border border-default bg-default divide-y divide-default overflow-hidden">
      <NuxtLink
        v-for="item in group.items"
        :key="item.to"
        :to="item.to"
        class="group flex items-center gap-3.5 px-4 py-3.5 transition-colors hover:bg-muted/50"
      >
        <div class="flex items-center justify-center size-9 rounded-lg bg-muted/60 group-hover:bg-primary-50 dark:group-hover:bg-primary-950/40 transition-colors shrink-0">
          <UIcon
            :name="item.icon"
            class="size-4.5 text-muted group-hover:text-primary transition-colors"
          />
        </div>
        <div class="flex-1 min-w-0">
          <p class="text-sm font-medium">
            {{ item.label }}
          </p>
          <p class="text-xs text-muted mt-0.5 hidden sm:block">
            {{ item.description }}
          </p>
        </div>
        <UIcon
          name="i-lucide-chevron-right"
          class="size-4 text-muted shrink-0 transition-transform group-hover:translate-x-0.5"
        />
      </NuxtLink>
    </div>
  </div>
</template>
