<script setup lang="ts">
import type { RunOut } from '~/types/run'

const props = defineProps<{ run: RunOut }>()

const statusIndicator = computed(() => {
  switch (props.run.status) {
    case 'success': return { color: 'bg-green-500', ring: 'ring-green-500/20' }
    case 'error': return { color: 'bg-red-500', ring: 'ring-red-500/20' }
    case 'running': return { color: 'bg-blue-500', ring: 'ring-blue-500/20' }
    case 'pending': return { color: 'bg-gray-400', ring: 'ring-gray-400/20' }
    case 'timeout': return { color: 'bg-amber-500', ring: 'ring-amber-500/20' }
    default: return { color: 'bg-gray-400', ring: 'ring-gray-400/20' }
  }
})

const timeAgo = computed(() => {
  const diff = Date.now() - new Date(props.run.created_at).getTime()
  const minutes = Math.floor(diff / 60000)
  if (minutes < 1) return 'Just now'
  if (minutes < 60) return `${minutes}m ago`
  const hours = Math.floor(minutes / 60)
  if (hours < 24) return `${hours}h ago`
  const days = Math.floor(hours / 24)
  if (days < 30) return `${days}d ago`
  return new Date(props.run.created_at).toLocaleDateString()
})
</script>

<template>
  <NuxtLink
    :to="`/runs/${run.id}`"
    class="group flex items-center gap-4 rounded-xl border border-gray-200 dark:border-gray-800 bg-white dark:bg-gray-900 p-4 transition-all hover:shadow-md hover:border-gray-300 dark:hover:border-gray-700"
  >
    <!-- Status indicator dot -->
    <div class="flex items-center justify-center shrink-0">
      <span
        class="w-2.5 h-2.5 rounded-full ring-4"
        :class="[statusIndicator.color, statusIndicator.ring, { 'animate-pulse': run.status === 'running' }]"
      />
    </div>

    <!-- Content -->
    <div class="flex-1 min-w-0">
      <p class="text-sm font-medium truncate group-hover:text-primary transition-colors">
        {{ run.task }}
      </p>
      <div class="flex items-center gap-2 mt-1.5 text-xs text-muted">
        <span
          v-if="run.agent_name"
          class="inline-flex items-center gap-1 px-1.5 py-0.5 rounded-md bg-gray-100 dark:bg-gray-800 font-medium"
        >
          <UIcon name="i-lucide-bot" class="w-3 h-3" />
          {{ run.agent_name }}
        </span>
        <span class="truncate">{{ timeAgo }}</span>
        <template v-if="run.duration_ms">
          <span class="text-gray-300 dark:text-gray-600">&middot;</span>
          <span>{{ formatDuration(run.duration_ms) }}</span>
        </template>
        <template v-if="run.credits_used">
          <span class="text-gray-300 dark:text-gray-600">&middot;</span>
          <span>{{ formatCredits(run.credits_used) }}</span>
        </template>
      </div>
    </div>

    <!-- Status badge -->
    <RunStatusBadge :status="run.status" class="shrink-0" />

    <!-- Arrow -->
    <UIcon
      name="i-lucide-chevron-right"
      class="w-4 h-4 text-muted shrink-0 opacity-0 -translate-x-1 group-hover:opacity-100 group-hover:translate-x-0 transition-all"
    />
  </NuxtLink>
</template>
