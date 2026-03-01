<script setup lang="ts">
defineProps<{
  checkingOut: boolean
  checkingOutPack: string | null
}>()

const emit = defineEmits<{
  buy: [pack: string]
}>()

const creditPacks = [
  { key: '100', amount: 100, price: '$5', perCredit: '$0.050', savings: '' },
  { key: '500', amount: 500, price: '$22', perCredit: '$0.044', savings: 'Save 12%' },
  { key: '1500', amount: 1500, price: '$55', perCredit: '$0.037', savings: 'Save 27%' }
]
</script>

<template>
  <div>
    <h2 class="text-base font-semibold mb-3 sm:mb-4">
      Credit Packs
    </h2>
    <div class="grid grid-cols-1 sm:grid-cols-3 gap-3 sm:gap-4">
      <div
        v-for="pack in creditPacks"
        :key="pack.amount"
        class="relative flex items-center sm:flex-col sm:items-start gap-4 sm:gap-0 rounded-xl border border-gray-200 dark:border-gray-800 bg-white dark:bg-gray-900 p-4 sm:p-5 transition-shadow hover:shadow-md"
      >
        <span
          v-if="pack.savings"
          class="absolute -top-2 right-3 sm:right-4 px-2 py-0.5 text-xs font-semibold bg-emerald-500 text-white rounded-full"
        >
          {{ pack.savings }}
        </span>
        <div class="flex items-center justify-center w-11 h-11 rounded-xl bg-amber-100 dark:bg-amber-900/30 sm:mb-3 shrink-0">
          <UIcon
            name="i-lucide-package"
            class="w-5 h-5 text-amber-600 dark:text-amber-400"
          />
        </div>
        <div class="flex-1 sm:flex-none">
          <p class="text-sm font-semibold">
            {{ pack.amount.toLocaleString() }} Credits
          </p>
          <div class="flex items-baseline gap-1.5 mt-1">
            <span class="text-xl sm:text-2xl font-bold tabular-nums">{{ pack.price }}</span>
            <span class="text-xs text-muted">{{ pack.perCredit }}/credit</span>
          </div>
        </div>
        <button
          class="sm:mt-3 sm:w-full px-4 py-2 rounded-lg text-sm font-medium transition-colors cursor-pointer"
          :class="checkingOut && checkingOutPack === pack.key
            ? 'bg-amber-500 text-white opacity-70'
            : 'bg-amber-500 hover:bg-amber-600 text-white'"
          :disabled="checkingOut"
          @click="emit('buy', pack.key)"
        >
          <span
            v-if="checkingOut && checkingOutPack === pack.key"
            class="flex items-center justify-center gap-2"
          >
            <UIcon
              name="i-lucide-loader-2"
              class="w-4 h-4 animate-spin"
            />
            Redirecting...
          </span>
          <span v-else>Buy Now</span>
        </button>
      </div>
    </div>
  </div>
</template>
