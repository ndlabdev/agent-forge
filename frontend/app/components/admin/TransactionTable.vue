<script setup lang="ts">
import type { TableColumn } from '@nuxt/ui'
import type { AdminTransactionOut } from '~/types/admin'
import { useAdminTransactionsQuery } from '~/queries/useAdmin'

const TRANSACTION_TYPES: Record<string, { label: string, color: 'success' | 'error' | 'warning' | 'info' | 'neutral' }> = {
  topup: { label: 'Top Up', color: 'success' },
  purchase: { label: 'Purchase', color: 'success' },
  adjustment: { label: 'Adjustment', color: 'warning' },
  usage: { label: 'Usage', color: 'error' },
  subscription: { label: 'Subscription', color: 'info' },
  refund: { label: 'Refund', color: 'neutral' }
}

const TRANSACTION_TYPE_OPTIONS = Object.entries(TRANSACTION_TYPES).map(([value, { label }]) => ({ label, value }))

const page = ref(1)
const filterUserId = ref('')
const debouncedUserId = refDebounced(filterUserId, 400)
const filterType = ref<string | undefined>()

// Reset page on filter change
watch([debouncedUserId, filterType], () => {
  page.value = 1
})

const params = computed(() => ({
  page: page.value,
  limit: 10,
  ...(debouncedUserId.value ? { user_id: debouncedUserId.value } : {}),
  ...(filterType.value ? { type: filterType.value } : {})
}))

const { data, isFetching } = useAdminTransactionsQuery(params)

const transactions = computed(() => data.value?.data ?? [])
const meta = computed(() => data.value?.meta ?? { total: 0, page: 1, limit: 10, total_pages: 1 })

const hasActiveFilters = computed(() => !!filterUserId.value || filterType.value !== undefined)

function clearFilters() {
  filterUserId.value = ''
  filterType.value = undefined
}

const columns: TableColumn<AdminTransactionOut>[] = [
  { accessorKey: 'created_at', header: 'Date' },
  { accessorKey: 'type', header: 'Type' },
  { accessorKey: 'user_id', header: 'Target' },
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

function getTypeInfo(type: string) {
  return TRANSACTION_TYPES[type] ?? { label: type, color: 'neutral' as const }
}
</script>

<template>
  <section class="space-y-3">
    <div class="flex items-center justify-between px-1">
      <div>
        <h2 class="text-sm font-semibold">
          Recent Transactions
        </h2>
        <p class="text-xs text-muted mt-0.5">
          Platform-wide credit transaction log
        </p>
      </div>
      <UBadge
        v-if="meta.total > 0"
        color="neutral"
        variant="subtle"
        size="xs"
      >
        {{ meta.total }} total
      </UBadge>
    </div>

    <div class="rounded-xl border border-default bg-default overflow-hidden">
      <!-- Filters -->
      <div class="flex items-center gap-3 flex-wrap p-3 border-b border-default">
        <UInput
          v-model="filterUserId"
          icon="i-lucide-search"
          placeholder="Filter by user ID..."
          class="flex-1 min-w-48"
        />
        <USelect
          :model-value="filterType"
          :items="TRANSACTION_TYPE_OPTIONS"
          value-key="value"
          placeholder="All Types"
          class="w-40"
          @update:model-value="filterType = $event || undefined"
        />
        <UButton
          v-if="hasActiveFilters"
          icon="i-lucide-x"
          label="Clear"
          variant="ghost"
          color="neutral"
          size="xs"
          @click="clearFilters"
        />
      </div>

      <!-- Table -->
      <UTable
        :data="transactions"
        :columns="columns"
        :loading="isFetching"
      >
        <template #created_at-cell="{ row }">
          <span class="whitespace-nowrap text-muted text-xs">
            {{ row.original.created_at ? formatDateTimeShort(row.original.created_at) : '—' }}
          </span>
        </template>

        <template #type-cell="{ row }">
          <UBadge
            :color="getTypeInfo(row.original.type).color"
            variant="subtle"
            size="xs"
          >
            {{ getTypeInfo(row.original.type).label }}
          </UBadge>
        </template>

        <template #user_id-cell="{ row }">
          <div
            v-if="row.original.user_email"
            class="flex items-center gap-2"
          >
            <UAvatar
              :src="row.original.user_avatar_url ?? undefined"
              :alt="row.original.user_name ?? row.original.user_email"
              size="2xs"
            />
            <div class="flex flex-col min-w-0">
              <span class="text-xs truncate max-w-36">
                {{ row.original.user_email }}
              </span>
              <span
                v-if="row.original.user_name"
                class="text-[10px] text-muted truncate max-w-36"
              >
                {{ row.original.user_name }}
              </span>
            </div>
          </div>
          <div
            v-else-if="row.original.org_name"
            class="flex items-center gap-2"
          >
            <UAvatar
              icon="i-lucide-building-2"
              size="2xs"
              :ui="{ icon: 'size-3' }"
            />
            <div class="flex flex-col min-w-0">
              <span class="text-xs truncate max-w-36">
                {{ row.original.org_name }}
              </span>
              <span class="text-[10px] text-muted">
                Organization
              </span>
            </div>
          </div>
          <span
            v-else
            class="text-xs text-muted"
          >
            —
          </span>
        </template>

        <template #description-cell="{ row }">
          <span class="text-xs text-muted truncate max-w-48 block">
            {{ row.original.description || '—' }}
          </span>
        </template>

        <template #amount-cell="{ row }">
          <span
            class="text-xs font-semibold tabular-nums whitespace-nowrap"
            :class="row.original.amount > 0
              ? 'text-emerald-600 dark:text-emerald-400'
              : 'text-red-500 dark:text-red-400'"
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
              {{ hasActiveFilters ? 'No matching transactions' : 'No transactions yet' }}
            </p>
            <p class="text-xs text-muted">
              {{ hasActiveFilters ? 'Try adjusting your filters' : 'Credit transactions will appear here' }}
            </p>
          </div>
        </template>
      </UTable>

      <!-- Pagination -->
      <div
        v-if="meta.total_pages > 1"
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
