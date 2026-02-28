<script setup lang="ts">
import { useCreditsQuery } from '~/queries/useCredits'

const { data: balance, refetch, isFetching } = useCreditsQuery()
</script>

<template>
  <div class="flex items-center gap-1.5">
    <div class="flex items-center gap-1.5 px-2.5 py-1 rounded-lg bg-amber-50 dark:bg-amber-900/20 border border-amber-200/60 dark:border-amber-800/40">
      <UIcon name="i-lucide-coins" class="w-3.5 h-3.5 text-amber-500" />
      <span class="text-xs font-semibold tabular-nums text-amber-700 dark:text-amber-400">
        {{ balance ?? 0 }}
      </span>
    </div>
    <UTooltip arrow text="Refresh credits">
      <UButton
        icon="i-lucide-refresh-cw"
        size="xs"
        color="neutral"
        variant="ghost"
        :loading="isFetching"
        aria-label="Refresh credits"
        @click="() => { refetch() }"
      />
    </UTooltip>
  </div>
</template>
