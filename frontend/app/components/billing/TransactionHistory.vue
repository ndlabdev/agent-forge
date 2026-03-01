<script setup lang="ts">
import { useTransactionsQuery } from '~/queries/useBilling'

const page = ref(1)
const { data, isFetching } = useTransactionsQuery(page)

const transactions = computed(() => data.value?.data ?? [])
const meta = computed(() => data.value?.meta ?? { total: 0, page: 1, limit: 10 })
const totalPages = computed(() => Math.ceil(meta.value.total / meta.value.limit) || 1)

function formatDate(iso: string | null) {
  if (!iso) return '—'
  return new Date(iso).toLocaleDateString('en-US', {
    month: 'short',
    day: 'numeric',
    hour: '2-digit',
    minute: '2-digit'
  })
}
</script>

<template>
  <div>
    <h2 class="text-base font-semibold mb-3 sm:mb-4">
      Transaction History
    </h2>

    <div class="rounded-xl border border-gray-200 dark:border-gray-800 bg-white dark:bg-gray-900 overflow-hidden">
      <!-- Empty state -->
      <div
        v-if="!isFetching && transactions.length === 0"
        class="p-8 text-center text-sm text-muted"
      >
        No transactions yet.
      </div>

      <!-- Table -->
      <div
        v-else
        class="overflow-x-auto"
      >
        <table class="w-full text-sm">
          <thead>
            <tr class="border-b border-gray-200 dark:border-gray-800 text-left text-xs text-muted uppercase tracking-wider">
              <th class="px-4 py-3 font-medium">
                Date
              </th>
              <th class="px-4 py-3 font-medium">
                Type
              </th>
              <th class="px-4 py-3 font-medium">
                Description
              </th>
              <th class="px-4 py-3 font-medium text-right">
                Amount
              </th>
              <th class="px-4 py-3 font-medium text-right">
                Balance
              </th>
            </tr>
          </thead>
          <tbody class="divide-y divide-gray-100 dark:divide-gray-800">
            <tr
              v-for="t in transactions"
              :key="t.id"
              class="hover:bg-gray-50 dark:hover:bg-gray-800/50 transition-colors"
            >
              <td class="px-4 py-3 whitespace-nowrap text-muted">
                {{ formatDate(t.created_at) }}
              </td>
              <td class="px-4 py-3 whitespace-nowrap">
                <span
                  class="inline-flex items-center px-2 py-0.5 rounded-full text-xs font-medium"
                  :class="t.amount > 0
                    ? 'bg-emerald-100 text-emerald-700 dark:bg-emerald-900/30 dark:text-emerald-400'
                    : 'bg-red-100 text-red-700 dark:bg-red-900/30 dark:text-red-400'"
                >
                  {{ t.type === 'topup' ? 'Top Up' : 'Usage' }}
                </span>
              </td>
              <td class="px-4 py-3 text-muted truncate max-w-[200px]">
                {{ t.description || '—' }}
              </td>
              <td
                class="px-4 py-3 text-right font-medium tabular-nums whitespace-nowrap"
                :class="t.amount > 0 ? 'text-emerald-600 dark:text-emerald-400' : 'text-red-600 dark:text-red-400'"
              >
                {{ t.amount > 0 ? '+' : '' }}{{ t.amount }}
              </td>
              <td class="px-4 py-3 text-right tabular-nums text-muted whitespace-nowrap">
                {{ t.balance_after }}
              </td>
            </tr>
          </tbody>
        </table>
      </div>

      <!-- Loading -->
      <div
        v-if="isFetching"
        class="p-4 text-center text-sm text-muted"
      >
        Loading...
      </div>

      <!-- Pagination -->
      <div
        v-if="totalPages > 1"
        class="flex items-center justify-between px-4 py-3 border-t border-gray-200 dark:border-gray-800"
      >
        <span class="text-xs text-muted">
          Page {{ page }} of {{ totalPages }} ({{ meta.total }} total)
        </span>
        <div class="flex gap-2">
          <button
            :disabled="page <= 1"
            class="px-3 py-1.5 rounded-lg text-xs font-medium transition-colors"
            :class="page <= 1
              ? 'bg-gray-100 dark:bg-gray-800 text-muted opacity-50 cursor-not-allowed'
              : 'bg-gray-100 dark:bg-gray-800 text-muted hover:bg-gray-200 dark:hover:bg-gray-700 cursor-pointer'"
            @click="page--"
          >
            Previous
          </button>
          <button
            :disabled="page >= totalPages"
            class="px-3 py-1.5 rounded-lg text-xs font-medium transition-colors"
            :class="page >= totalPages
              ? 'bg-gray-100 dark:bg-gray-800 text-muted opacity-50 cursor-not-allowed'
              : 'bg-gray-100 dark:bg-gray-800 text-muted hover:bg-gray-200 dark:hover:bg-gray-700 cursor-pointer'"
            @click="page++"
          >
            Next
          </button>
        </div>
      </div>
    </div>
  </div>
</template>
