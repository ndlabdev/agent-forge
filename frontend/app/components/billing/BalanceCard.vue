<script setup lang="ts">
import { useCreditsQuery } from '~/queries/useCredits'
import { useUserQuery } from '~/queries/useUser'
import { TIER_CREDITS } from '~/utils/constants'

// Low-balance warning fires at 20% of the tier's monthly allowance so paid
// users get an early signal instead of finding out mid-task. TIER_CREDITS
// in constants.ts is the single source of truth (mirrors backend
// PLAN_CONFIG). See docs/PRICING.md.
const LOW_BALANCE_PCT = 0.2

const { data: credits, refetch, isFetching } = useCreditsQuery()
const { data: userData } = useUserQuery()

const tier = computed(() => (userData.value?.data?.tier ?? 'free') as keyof typeof TIER_CREDITS)
const allowance = computed(() => TIER_CREDITS[tier.value] ?? TIER_CREDITS.free)
const lowThreshold = computed(() => Math.max(10, Math.floor(allowance.value * LOW_BALANCE_PCT)))
const isLowBalance = computed(() => (credits.value ?? 0) <= lowThreshold.value)
const usagePct = computed(() => {
  const used = allowance.value - (credits.value ?? 0)
  return Math.min(100, Math.max(0, Math.round((used / allowance.value) * 100)))
})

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
      <div class="flex-1 min-w-0">
        <div>
          <span class="text-2xl font-bold tabular-nums tracking-tight">{{ formatNumber(credits ?? 0) }}</span>
          <span class="text-sm text-muted ml-1.5">/ {{ formatNumber(allowance) }} credits</span>
        </div>
        <!-- Usage bar -->
        <div class="mt-1.5 h-1 rounded-full bg-muted/40 overflow-hidden">
          <div
            class="h-full transition-all duration-300"
            :class="isLowBalance ? 'bg-red-500' : 'bg-amber-500'"
            :style="{ width: `${usagePct}%` }"
          />
        </div>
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
        Low balance ({{ Math.round((credits ?? 0) / allowance * 100) }}% remaining) — buy credits below or your agents will stop on the next run.
      </p>
    </div>
  </div>
</template>
