<script setup lang="ts">
import type { VariantOut } from '~/types/ab-test'

interface Props {
  variant: VariantOut
  isBestCost: boolean
  isBestSpeed: boolean
  isBestSuccess: boolean
}

defineProps<Props>()

const metrics = [
  { key: 'success_rate', label: 'Success', icon: 'i-lucide-check-circle', color: 'green' },
  { key: 'avg_cost', label: 'Avg Cost', icon: 'i-lucide-coins', color: 'amber' },
  { key: 'avg_duration_ms', label: 'Speed', icon: 'i-lucide-zap', color: 'blue' },
  { key: 'avg_tokens', label: 'Tokens', icon: 'i-lucide-hash', color: 'violet' },
  { key: 'avg_output_length', label: 'Output', icon: 'i-lucide-file-text', color: 'cyan' },
  { key: 'total_runs', label: 'Runs', icon: 'i-lucide-play-circle', color: 'rose' }
] as const

const colorMap: Record<string, { bg: string, icon: string }> = {
  green: { bg: 'bg-green-50 dark:bg-green-950/40', icon: 'text-green-600 dark:text-green-400' },
  amber: { bg: 'bg-amber-50 dark:bg-amber-950/40', icon: 'text-amber-600 dark:text-amber-400' },
  blue: { bg: 'bg-blue-50 dark:bg-blue-950/40', icon: 'text-blue-600 dark:text-blue-400' },
  violet: { bg: 'bg-violet-50 dark:bg-violet-950/40', icon: 'text-violet-600 dark:text-violet-400' },
  cyan: { bg: 'bg-cyan-50 dark:bg-cyan-950/40', icon: 'text-cyan-600 dark:text-cyan-400' },
  rose: { bg: 'bg-rose-50 dark:bg-rose-950/40', icon: 'text-rose-600 dark:text-rose-400' }
}
</script>

<template>
  <div class="rounded-xl border border-default bg-default p-4 transition-shadow hover:shadow-sm">
    <!-- Header -->
    <div class="flex items-center justify-between mb-3">
      <div class="flex items-center gap-2 min-w-0">
        <div class="flex items-center justify-center size-7 rounded-lg bg-primary/10 shrink-0">
          <UIcon
            name="i-lucide-git-branch"
            class="size-3.5 text-primary"
          />
        </div>
        <h4 class="text-sm font-semibold truncate">
          {{ variant.name }}
        </h4>
      </div>
      <div class="flex gap-1 shrink-0">
        <UBadge
          v-if="isBestCost"
          color="success"
          variant="subtle"
          size="xs"
        >
          Cheapest
        </UBadge>
        <UBadge
          v-if="isBestSpeed"
          color="info"
          variant="subtle"
          size="xs"
        >
          Fastest
        </UBadge>
        <UBadge
          v-if="isBestSuccess"
          color="primary"
          variant="subtle"
          size="xs"
        >
          Best
        </UBadge>
      </div>
    </div>

    <!-- Model tag -->
    <div
      v-if="variant.model"
      class="mb-3"
    >
      <span class="inline-flex items-center gap-1 text-[11px] font-medium px-2 py-0.5 rounded-md bg-elevated text-muted">
        <UIcon
          name="i-lucide-cpu"
          class="size-3"
        />
        {{ variant.model }}
      </span>
    </div>

    <!-- Empty state -->
    <div
      v-if="variant.total_runs === 0"
      class="flex items-center justify-center py-4"
    >
      <p class="text-xs text-muted italic">
        No runs yet
      </p>
    </div>

    <!-- Metrics grid -->
    <div
      v-else
      class="grid grid-cols-2 gap-2"
    >
      <div
        v-for="m in metrics"
        :key="m.key"
        class="flex items-center gap-2 rounded-lg p-2 bg-elevated/50"
      >
        <div
          class="flex items-center justify-center size-6 rounded shrink-0"
          :class="colorMap[m.color]?.bg"
        >
          <UIcon
            :name="m.icon"
            class="size-3"
            :class="colorMap[m.color]?.icon"
          />
        </div>
        <div class="min-w-0">
          <p class="text-[10px] text-muted leading-none mb-0.5">
            {{ m.label }}
          </p>
          <p class="text-xs font-semibold tabular-nums truncate">
            <template v-if="m.key === 'success_rate'">
              {{ (variant.success_rate ?? 0).toFixed(0) }}%
            </template>
            <template v-else-if="m.key === 'avg_cost'">
              ${{ (variant.avg_cost ?? 0).toFixed(4) }}
            </template>
            <template v-else-if="m.key === 'avg_duration_ms'">
              {{ formatDuration(variant.avg_duration_ms) }}
            </template>
            <template v-else-if="m.key === 'avg_tokens'">
              {{ formatNumber(Math.round(variant.avg_tokens ?? 0)) }}
            </template>
            <template v-else-if="m.key === 'avg_output_length'">
              {{ formatNumber(Math.round(variant.avg_output_length ?? 0)) }}
            </template>
            <template v-else-if="m.key === 'total_runs'">
              {{ variant.total_runs }}
            </template>
          </p>
        </div>
      </div>
    </div>
  </div>
</template>
