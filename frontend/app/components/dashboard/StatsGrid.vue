<script setup lang="ts">
interface StatItem {
  label: string
  value: string | number
  icon: string
  iconBg: string
  iconColor: string
}

defineProps<{ stats: StatItem[] }>()
</script>

<template>
  <div class="grid grid-cols-2 sm:grid-cols-4 gap-3 sm:gap-4">
    <div
      v-for="stat in stats"
      :key="stat.label"
      class="flex items-center gap-3 sm:gap-4 rounded-xl border border-gray-200 dark:border-gray-800 bg-white dark:bg-gray-900 p-3 sm:p-4 transition-shadow hover:shadow-md"
    >
      <div
        class="flex items-center justify-center w-11 h-11 rounded-xl shrink-0"
        :class="stat.iconBg"
      >
        <UIcon
          :name="stat.icon"
          class="w-5 h-5"
          :class="stat.iconColor"
        />
      </div>
      <div>
        <p class="text-2xl font-bold leading-none">
          {{ stat.value }}
        </p>
        <p class="text-xs text-muted mt-1">
          {{ stat.label }}
        </p>
      </div>
    </div>
  </div>
</template>
