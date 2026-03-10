<script setup lang="ts">
const links = [
  { label: 'Users', description: 'Manage accounts & tiers', icon: 'i-lucide-users', to: '/admin/users', color: 'bg-blue-50 dark:bg-blue-950/40 text-blue-600 dark:text-blue-400' },
  { label: 'Agents', description: 'Moderate & review agents', icon: 'i-lucide-bot', to: '/admin/agents', color: 'bg-violet-50 dark:bg-violet-950/40 text-violet-600 dark:text-violet-400' },
  { label: 'Runs', description: 'Monitor all runs', icon: 'i-lucide-play-circle', to: '/admin/runs', color: 'bg-green-50 dark:bg-green-950/40 text-green-600 dark:text-green-400' },
  { label: 'Organizations', description: 'Manage teams & orgs', icon: 'i-lucide-building-2', to: '/admin/orgs', color: 'bg-amber-50 dark:bg-amber-950/40 text-amber-600 dark:text-amber-400' },
  { label: 'Billing', description: 'Credits & transactions', icon: 'i-lucide-credit-card', to: '/admin/billing', color: 'bg-cyan-50 dark:bg-cyan-950/40 text-cyan-600 dark:text-cyan-400' },
  { label: 'Audit Logs', description: 'Security & activity', icon: 'i-lucide-shield', to: '/admin/audit-logs', color: 'bg-rose-50 dark:bg-rose-950/40 text-rose-600 dark:text-rose-400' }
]
</script>

<template>
  <div>
    <h3 class="text-sm font-semibold mb-3">
      Quick Actions
    </h3>
    <div class="grid grid-cols-2 sm:grid-cols-3 gap-3">
      <NuxtLink
        v-for="link in links"
        :key="link.to"
        :to="link.to"
        class="group flex items-center gap-3 rounded-xl border border-default bg-default p-4 transition-all hover:shadow-sm hover:border-primary/30"
      >
        <div
          class="flex items-center justify-center size-10 rounded-lg shrink-0"
          :class="link.color"
        >
          <UIcon
            :name="link.icon"
            class="size-5"
          />
        </div>
        <div class="min-w-0">
          <p class="text-sm font-semibold group-hover:text-primary transition-colors">
            {{ link.label }}
          </p>
          <p class="text-xs text-muted mt-0.5 truncate">
            {{ link.description }}
          </p>
        </div>
      </NuxtLink>
    </div>
  </div>
</template>
