<script setup lang="ts">
import { useCreditsQuery } from '~/queries/useCredits'

const { data: balance, refetch, isFetching } = useCreditsQuery()
</script>

<template>
  <div class="flex items-center gap-1.5">
    <UBadge color="primary" variant="subtle" class="font-mono tabular-nums">
      {{ balance ?? 0 }} credits
    </UBadge>
    <UButton
      icon="i-lucide-refresh-cw"
      size="xs"
      color="neutral"
      variant="ghost"
      :loading="isFetching"
      aria-label="Refresh credits"
      @click="() => { refetch() }"
    />
  </div>
</template>
