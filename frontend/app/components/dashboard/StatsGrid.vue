<script setup lang="ts">
type StatColor = 'amber' | 'blue' | 'green' | 'violet'

interface StatItem {
  label: string
  value: string | number
  icon: string
  color: StatColor
}

defineProps<{ stats: StatItem[] }>()

const colorMap: Record<StatColor, { bg: string, text: string }> = {
  amber: { bg: 'bg-amber-100 dark:bg-amber-900/30', text: 'text-amber-600 dark:text-amber-400' },
  blue: { bg: 'bg-blue-100 dark:bg-blue-900/30', text: 'text-blue-600 dark:text-blue-400' },
  green: { bg: 'bg-green-100 dark:bg-green-900/30', text: 'text-green-600 dark:text-green-400' },
  violet: { bg: 'bg-violet-100 dark:bg-violet-900/30', text: 'text-violet-600 dark:text-violet-400' }
}
</script>

<template>
  <div class="grid grid-cols-2 lg:grid-cols-4 gap-3 sm:gap-4">
    <div
      v-for="stat in stats"
      :key="stat.label"
      class="rounded-xl border border-default bg-default p-4 transition-shadow hover:shadow-sm"
    >
      <div class="flex items-center justify-between">
        <p class="text-xs font-medium text-muted">
          {{ stat.label }}
        </p>
        <div
          class="flex items-center justify-center size-8 rounded-lg"
          :class="colorMap[stat.color].bg"
        >
          <UIcon
            :name="stat.icon"
            class="size-4"
            :class="colorMap[stat.color].text"
          />
        </div>
      </div>
      <p class="text-2xl font-bold mt-2 tabular-nums">
        {{ stat.value }}
      </p>
    </div>
  </div>
</template>
