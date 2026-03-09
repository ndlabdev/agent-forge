<script setup lang="ts">
import { useCreditsQuery } from '~/queries/useCredits'

const LOW_BALANCE_THRESHOLD = 10

const { data: credits, refetch, isFetching } = useCreditsQuery()
const isLowBalance = computed(() => (credits.value ?? 0) <= LOW_BALANCE_THRESHOLD)

function handleRefresh() {
  void refetch()
}
</script>

<template>
  <div
    class="rounded-xl border bg-default px-5 py-4"
    :class="isLowBalance ? 'border-red-300 dark:border-red-500/40' : 'border-default'"
  >
    <div class="flex items-center justify-between mb-3">
      <span class="text-xs font-medium text-muted uppercase tracking-wider">Credit Balance</span>
      <UButton
        icon="i-lucide-refresh-cw"
        color="neutral"
        variant="ghost"
        size="xs"
        :loading="isFetching"
        aria-label="Refresh"
        @click="handleRefresh"
      />
    </div>
    <div class="flex items-center gap-3">
      <div
        class="flex items-center justify-center size-10 rounded-lg shrink-0"
        :class="isLowBalance ? 'bg-red-100 dark:bg-red-900/30' : 'bg-amber-100 dark:bg-amber-900/30'"
      >
        <UIcon
          :name="isLowBalance ? 'i-lucide-triangle-alert' : 'i-lucide-coins'"
          class="size-5"
          :class="isLowBalance ? 'text-red-600 dark:text-red-400' : 'text-amber-600 dark:text-amber-400'"
        />
      </div>
      <div>
        <span class="text-2xl font-bold tabular-nums tracking-tight">{{ formatNumber(credits ?? 0) }}</span>
        <span class="text-sm text-muted ml-1.5">credits</span>
      </div>
    </div>

    <!-- Low balance warning -->
    <div
      v-if="isLowBalance"
      class="flex items-center gap-2 mt-3 px-3 py-2 rounded-lg bg-red-50 dark:bg-red-950/30 border border-red-200 dark:border-red-800/40"
    >
      <UIcon
        name="i-lucide-alert-circle"
        class="size-3.5 text-red-500 dark:text-red-400 shrink-0"
      />
      <p class="text-xs text-red-700 dark:text-red-300">
        Low balance — buy credits below to keep your agents running.
      </p>
    </div>
  </div>
</template>
