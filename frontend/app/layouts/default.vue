<script setup lang="ts">
const route = useRoute()

const pageTitle = computed(() => {
  const path = route.path
  if (path === '/') return 'Dashboard'
  if (path.startsWith('/agents/new')) return 'New Agent'
  if (path.match(/^\/agents\/[^/]+$/)) return 'Edit Agent'
  if (path === '/agents') return 'Agents'
  if (path.match(/^\/runs\/[^/]+$/)) return 'Run Detail'
  if (path === '/runs') return 'Run History'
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
