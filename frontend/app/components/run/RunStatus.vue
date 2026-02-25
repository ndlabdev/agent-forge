<script setup lang="ts">
import type { RunOut } from '~/types/api'

const props = defineProps<{ status: RunOut['status'] }>()

const config = computed(() => {
  switch (props.status) {
    case 'pending': return { color: 'neutral' as const, icon: 'i-lucide-clock', label: 'Pending' }
    case 'running': return { color: 'info' as const, icon: 'i-lucide-loader-circle', label: 'Running' }
    case 'success': return { color: 'success' as const, icon: 'i-lucide-check-circle', label: 'Success' }
    case 'error': return { color: 'error' as const, icon: 'i-lucide-x-circle', label: 'Error' }
    case 'timeout': return { color: 'warning' as const, icon: 'i-lucide-timer-off', label: 'Timeout' }
    default: return { color: 'neutral' as const, icon: 'i-lucide-circle', label: props.status }
  }
})
</script>

<template>
  <UBadge :color="config.color" variant="subtle" class="gap-1">
    <UIcon
      :name="config.icon"
      class="w-3.5 h-3.5"
      :class="{ 'animate-spin': status === 'running' }"
    />
    {{ config.label }}
  </UBadge>
</template>
