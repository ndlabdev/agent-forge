<script setup lang="ts">
const credits = useCreditsStore()
const loading = ref(false)

async function onRefresh() {
  loading.value = true
  await credits.refresh()
  loading.value = false
}
</script>

<template>
  <div class="flex items-center gap-1.5">
    <UBadge color="primary" variant="subtle" class="font-mono tabular-nums">
      {{ credits.balance }} credits
    </UBadge>
    <UButton
      icon="i-lucide-refresh-cw"
      size="xs"
      color="neutral"
      variant="ghost"
      :loading="loading"
      aria-label="Refresh credits"
      @click="onRefresh"
    />
  </div>
</template>
