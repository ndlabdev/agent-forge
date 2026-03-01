<script setup lang="ts">
const pricingModels = [
  {
    name: 'Haiku 4.5',
    cost: 1,
    speed: 'Fastest',
    icon: 'i-lucide-zap',
    iconBg: 'bg-emerald-100 dark:bg-emerald-900/30',
    iconColor: 'text-emerald-600 dark:text-emerald-400',
    desc: 'Quick tasks, simple queries'
  },
  {
    name: 'Sonnet 4.6',
    cost: 3,
    speed: 'Balanced',
    icon: 'i-lucide-brain',
    iconBg: 'bg-blue-100 dark:bg-blue-900/30',
    iconColor: 'text-blue-600 dark:text-blue-400',
    desc: 'Most tasks, good balance'
  },
  {
    name: 'Opus 4.6',
    cost: 15,
    speed: 'Smartest',
    icon: 'i-lucide-sparkles',
    iconBg: 'bg-violet-100 dark:bg-violet-900/30',
    iconColor: 'text-violet-600 dark:text-violet-400',
    desc: 'Complex analysis, research'
  }
]
</script>

<template>
  <div>
    <h2 class="text-base font-semibold mb-3 sm:mb-4">
      Credit Cost per Model
    </h2>
    <div class="grid grid-cols-1 sm:grid-cols-3 gap-3 sm:gap-4">
      <div
        v-for="model in pricingModels"
        :key="model.name"
        class="flex sm:flex-col items-center sm:items-start gap-4 sm:gap-0 rounded-xl border border-gray-200 dark:border-gray-800 bg-white dark:bg-gray-900 p-4 sm:p-5 transition-shadow hover:shadow-md"
      >
        <div
          class="flex items-center justify-center w-11 h-11 rounded-xl sm:mb-4 shrink-0"
          :class="model.iconBg"
        >
          <UIcon
            :name="model.icon"
            class="w-5 h-5"
            :class="model.iconColor"
          />
        </div>
        <div class="flex-1 sm:flex-none">
          <p class="text-sm font-semibold">
            {{ model.name }}
          </p>
          <p class="text-xs text-muted mt-0.5">
            {{ model.desc }}
          </p>
          <div class="flex items-baseline gap-1 mt-2 sm:mt-3">
            <span class="text-xl sm:text-2xl font-bold tabular-nums">{{ model.cost }}</span>
            <span class="text-xs text-muted">credit{{ model.cost > 1 ? 's' : '' }} / run</span>
          </div>
        </div>
        <span class="self-start sm:self-auto inline-block mt-0 sm:mt-2 text-xs font-medium px-2 py-0.5 rounded-full bg-gray-100 dark:bg-gray-800 text-muted">
          {{ model.speed }}
        </span>
      </div>
    </div>
  </div>
</template>
