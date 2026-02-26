<script setup lang="ts">
defineProps<{ title: string }>()
</script>

<template>
  <header class="flex items-center justify-between h-14 px-6 border-b border-gray-200 dark:border-gray-800 bg-white dark:bg-gray-900 shrink-0">
    <h1 class="text-lg font-semibold">{{ title }}</h1>
    <div class="flex items-center gap-3">
      <BillingCreditBalance />
      <UColorModeButton />
    </div>
  </header>
</template>
