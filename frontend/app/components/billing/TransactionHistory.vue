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
  <section class="space-y-4">
    <div class="px-1">
      <h2 class="text-sm font-semibold">
        Transactions
      </h2>
      <p class="text-xs text-muted mt-0.5">
        Credit purchases and usage history
      </p>
    </div>

    <div class="rounded-xl border border-default bg-default overflow-hidden">
      <UTable
        :data="transactions"
        :columns="columns"
        :loading="isFetching"
      >
        <template #created_at-cell="{ row }">
          <span class="whitespace-nowrap text-muted text-xs">
            {{ formatDate(row.original.created_at) }}
          </span>
        </template>

        <template #type-cell="{ row }">
          <UBadge
            :color="row.original.amount > 0 ? 'success' : 'error'"
            variant="subtle"
            size="xs"
          >
            {{ row.original.type === 'topup' ? 'Top Up' : 'Usage' }}
          </UBadge>
        </template>

        <template #description-cell="{ row }">
          <span class="text-xs text-muted truncate max-w-48 block">
            {{ row.original.description || '—' }}
          </span>
        </template>

        <template #amount-cell="{ row }">
          <span
            class="text-xs font-semibold tabular-nums whitespace-nowrap"
            :class="row.original.amount > 0 ? 'text-emerald-600 dark:text-emerald-400' : 'text-red-500 dark:text-red-400'"
          >
            {{ row.original.amount > 0 ? '+' : '' }}{{ row.original.amount }}
          </span>
        </template>

        <template #balance_after-cell="{ row }">
          <span class="text-xs tabular-nums text-muted whitespace-nowrap">
            {{ row.original.balance_after }}
          </span>
        </template>

        <template #empty>
          <div class="flex flex-col items-center justify-center py-14 text-center">
            <div class="flex items-center justify-center size-10 rounded-xl bg-muted/60 mb-3">
              <UIcon
                name="i-lucide-receipt"
                class="size-5 text-muted"
              />
            </div>
            <p class="text-sm font-medium mb-0.5">
              No transactions yet
            </p>
            <p class="text-xs text-muted">
              Purchases and usage will appear here
            </p>
          </div>
        </template>
      </UTable>

      <div
        v-if="totalPages > 1"
        class="flex items-center justify-center px-4 py-3 border-t border-default"
      >
        <UPagination
          v-model:page="page"
          :total="meta.total"
          :items-per-page="meta.limit"
          size="sm"
        />
      </div>
    </div>
  </section>
</template>
