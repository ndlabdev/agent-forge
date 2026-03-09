<script setup lang="ts">
import { useCreditsQuery } from '~/queries/useCredits'

defineProps<{
  compact?: boolean
}>()

const { data: balance, refetch, isFetching } = useCreditsQuery()

function handleRefresh() {
  void refetch()
}
</script>

<template>
  <NuxtLink
    v-if="compact"
    to="/settings/billing"
    class="flex items-center gap-1.5 px-2.5 py-1 rounded-lg bg-amber-50 dark:bg-amber-950/30 border border-amber-200/60 dark:border-amber-800/40 transition-colors hover:bg-amber-100 dark:hover:bg-amber-950/50"
  >
    <UIcon
      name="i-lucide-coins"
      class="size-3.5 text-amber-500"
    />
    <span class="text-xs font-semibold tabular-nums text-amber-700 dark:text-amber-400">
      {{ formatNumber(balance ?? 0) }}
    </span>
  </NuxtLink>

  <NuxtLink
    v-else
    to="/settings/billing"
    class="group flex items-center gap-3 rounded-xl border border-default bg-default p-3 transition-all hover:shadow-md hover:border-amber-300 dark:hover:border-amber-700"
  >
    <div class="flex items-center justify-center size-9 rounded-lg bg-amber-100 dark:bg-amber-950/40 shrink-0">
      <UIcon
        name="i-lucide-coins"
        class="size-4.5 text-amber-600 dark:text-amber-400"
      />
    </div>
    <div class="flex-1 min-w-0">
      <p class="text-xs text-muted leading-none">
        Credits
      </p>
      <p class="text-sm font-bold tabular-nums mt-0.5 leading-none">
        {{ formatNumber(balance ?? 0) }}
      </p>
    </div>
    <UTooltip
      arrow
      text="Refresh"
    >
      <UButton
        icon="i-lucide-refresh-cw"
        size="xs"
        color="neutral"
        variant="ghost"
        :loading="isFetching"
        aria-label="Refresh credits"
        @click.prevent="handleRefresh"
      />
    </UTooltip>
  </NuxtLink>
</template>
