<script setup lang="ts">
import type { TableColumn } from '@nuxt/ui'
import type { Transaction } from '~/types/billing'
import { useTransactionsQuery } from '~/queries/useBilling'

const page = ref(1)
const { data, isFetching } = useTransactionsQuery(page)

const transactions = computed(() => data.value?.data ?? [])
const meta = computed(() => data.value?.meta ?? { total: 0, page: 1, limit: 10 })
const totalPages = computed(() => Math.ceil(meta.value.total / meta.value.limit) || 1)

const columns: TableColumn<Transaction>[] = [
  { accessorKey: 'created_at', header: 'Date' },
  { accessorKey: 'type', header: 'Type' },
  { accessorKey: 'description', header: 'Description' },
  {
    accessorKey: 'amount',
    header: 'Amount',
    meta: { class: { th: 'text-right', td: 'text-right' } }
  },
  {
    accessorKey: 'balance_after',
    header: 'Balance',
    meta: { class: { th: 'text-right', td: 'text-right' } }
  }
]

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
      <UTable
        :data="transactions"
        :columns="columns"
        :loading="isFetching"
      >
        <template #created_at-cell="{ row }">
          <span class="whitespace-nowrap text-muted">
            {{ formatDate(row.original.created_at) }}
          </span>
        </template>

        <template #type-cell="{ row }">
          <UBadge
            :color="row.original.amount > 0 ? 'success' : 'error'"
            variant="subtle"
            size="sm"
          >
            {{ row.original.type === 'topup' ? 'Top Up' : 'Usage' }}
          </UBadge>
        </template>

        <template #description-cell="{ row }">
          <span class="text-muted truncate max-w-50 block">
            {{ row.original.description || '—' }}
          </span>
        </template>

        <template #amount-cell="{ row }">
          <span
            class="font-medium tabular-nums whitespace-nowrap"
            :class="row.original.amount > 0 ? 'text-emerald-600 dark:text-emerald-400' : 'text-red-600 dark:text-red-400'"
          >
            {{ row.original.amount > 0 ? '+' : '' }}{{ row.original.amount }}
          </span>
        </template>

        <template #balance_after-cell="{ row }">
          <span class="tabular-nums text-muted whitespace-nowrap">
            {{ row.original.balance_after }}
          </span>
        </template>

        <template #empty>
          <div class="p-8 text-center text-sm text-muted">
            No transactions yet.
          </div>
        </template>
      </UTable>

      <!-- Pagination -->
      <div
        v-if="totalPages > 1"
        class="flex items-center justify-between px-4 py-3 border-t border-gray-200 dark:border-gray-800"
      >
        <span class="text-xs text-muted">
          {{ meta.total }} total
        </span>
        <UPagination
          v-model:page="page"
          :total="meta.total"
          :items-per-page="meta.limit"
          size="sm"
        />
      </div>
    </div>
  </div>
</template>
