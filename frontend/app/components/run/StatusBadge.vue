<script setup lang="ts">
import type { RunStatus } from '~/types/run'

const props = defineProps<{ status: RunStatus }>()

const statusConfig = computed(() => {
  switch (props.status) {
    case 'pending': return { color: 'neutral' as const, icon: 'i-lucide-clock', label: 'Pending' }
    case 'running': return { color: 'info' as const, icon: 'i-lucide-loader-circle', label: 'Running' }
    case 'waiting_approval': return { color: 'warning' as const, icon: 'i-lucide-shield-alert', label: 'Awaiting approval' }
    case 'success': return { color: 'success' as const, icon: 'i-lucide-check-circle', label: 'Success' }
    case 'error': return { color: 'error' as const, icon: 'i-lucide-x-circle', label: 'Failed' }
    case 'timeout': return { color: 'warning' as const, icon: 'i-lucide-timer-off', label: 'Timed out' }
    case 'cancelled': return { color: 'neutral' as const, icon: 'i-lucide-circle-stop', label: 'Stopped' }
    default: return { color: 'neutral' as const, icon: 'i-lucide-circle', label: props.status }
  }
})
</script>

<template>
  <!-- Outline: the status colour as text on the page's background reads at
       AA (on a 10% tint of itself it doesn't). -->
  <UBadge
    :color="statusConfig.color"
    variant="outline"
    class="gap-1"
  >
    <UIcon
      :name="statusConfig.icon"
      class="w-3.5 h-3.5"
      :class="{ 'animate-spin': status === 'running' }"
    />
    {{ statusConfig.label }}
  </UBadge>
</template>
