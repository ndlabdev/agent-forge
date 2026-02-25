<script setup lang="ts">
const auth = useAuthStore()
const route = useRoute()

const navItems = [
  { label: 'Dashboard', to: '/dashboard', icon: 'i-lucide-layout-dashboard' },
  { label: 'Agents', to: '/dashboard/agents', icon: 'i-lucide-bot' },
  { label: 'Runs', to: '/dashboard/runs', icon: 'i-lucide-play-circle' }
]

function isActive(path: string) {
  if (path === '/dashboard') return route.path === '/dashboard'
  return route.path.startsWith(path)
}
</script>

<template>
  <aside class="flex flex-col w-60 h-full border-r border-gray-200 dark:border-gray-800 bg-white dark:bg-gray-900">
    <!-- Logo -->
    <div class="flex items-center gap-2 px-4 h-16 border-b border-gray-200 dark:border-gray-800">
      <UIcon name="i-lucide-bot" class="w-6 h-6 text-primary" />
      <span class="text-lg font-bold">AgentForge</span>
    </div>

    <!-- Navigation -->
    <nav class="flex-1 p-3 space-y-0.5">
      <NuxtLink
        v-for="item in navItems"
        :key="item.to"
        :to="item.to"
        class="flex items-center gap-3 px-3 py-2 rounded-md text-sm font-medium transition-colors"
        :class="isActive(item.to)
          ? 'bg-primary-50 dark:bg-primary-950 text-primary'
          : 'text-gray-600 dark:text-gray-400 hover:bg-gray-100 dark:hover:bg-gray-800'"
      >
        <UIcon :name="item.icon" class="w-4 h-4 shrink-0" />
        {{ item.label }}
      </NuxtLink>
    </nav>

    <!-- User section -->
    <div class="p-3 border-t border-gray-200 dark:border-gray-800">
      <div class="flex items-center gap-3 px-3 py-2">
        <UAvatar :alt="auth.user?.name ?? auth.user?.email ?? 'U'" size="sm" />
        <div class="flex-1 min-w-0">
          <p class="text-sm font-medium truncate">{{ auth.user?.name ?? 'User' }}</p>
          <p class="text-xs text-muted truncate">{{ auth.user?.email }}</p>
        </div>
        <UButton
          icon="i-lucide-log-out"
          size="xs"
          color="neutral"
          variant="ghost"
          aria-label="Sign out"
          @click="auth.logout"
        />
      </div>
    </div>
  </aside>
</template>
