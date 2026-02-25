<script setup lang="ts">
const route = useRoute()

const pageTitle = computed(() => {
  const path = route.path
  if (path === '/dashboard') return 'Dashboard'
  if (path.startsWith('/dashboard/agents/new')) return 'New Agent'
  if (path.match(/^\/dashboard\/agents\/[^/]+$/)) return 'Edit Agent'
  if (path === '/dashboard/agents') return 'Agents'
  if (path.match(/^\/dashboard\/runs\/[^/]+$/)) return 'Run Detail'
  if (path === '/dashboard/runs') return 'Run History'
  return 'Dashboard'
})
</script>

<template>
  <div class="flex h-screen overflow-hidden">
    <LayoutAppSidebar />
    <div class="flex flex-col flex-1 min-w-0 overflow-hidden">
      <LayoutAppHeader :title="pageTitle" />
      <main class="flex-1 overflow-y-auto p-6">
        <slot />
      </main>
    </div>
  </div>
</template>
