<script setup lang="ts">
import type { AdminChatSessionOut, ChatSessionSortField } from '~/types/admin'
import { ADMIN_CHAT_SESSION_COLUMNS } from '~/utils/constants'

const props = defineProps<{
  sessions: AdminChatSessionOut[]
  loading: boolean
  sortBy: ChatSessionSortField
  sortOrder: 'asc' | 'desc'
  hasActiveFilters: boolean
}>()

const emit = defineEmits<{
  sort: [field: ChatSessionSortField]
  viewDetail: [session: AdminChatSessionOut]
  clearFilters: []
}>()

function getSortIcon(field: ChatSessionSortField) {
  if (props.sortBy !== field) return 'i-lucide-arrow-up-down'
  return props.sortOrder === 'asc' ? 'i-lucide-arrow-up' : 'i-lucide-arrow-down'
}

function isSortActive(field: ChatSessionSortField) {
  return props.sortBy === field
}
</script>

<template>
  <UTable
    :data="sessions"
    :columns="ADMIN_CHAT_SESSION_COLUMNS"
    :loading="loading"
    sticky
    class="w-full"
  >
    <!-- Sortable headers -->
    <template #title-header>
      <button
        class="flex items-center gap-1 hover:text-foreground transition-colors"
        @click="emit('sort', 'title')"
      >
        Title
        <UIcon
          :name="getSortIcon('title')"
          class="size-3.5"
          :class="isSortActive('title') ? 'text-primary' : 'text-muted'"
        />
      </button>
    </template>

    <template #agent-header>
      Agent
    </template>

    <template #owner-header>
      Owner
    </template>

    <template #messages-header>
      <button
        class="flex items-center gap-1 hover:text-foreground transition-colors"
        @click="emit('sort', 'message_count')"
      >
        Msgs
        <UIcon
          :name="getSortIcon('message_count')"
          class="size-3.5"
          :class="isSortActive('message_count') ? 'text-primary' : 'text-muted'"
        />
      </button>
    </template>

    <template #tokens-header>
      <button
        class="flex items-center gap-1 hover:text-foreground transition-colors"
        @click="emit('sort', 'total_tokens')"
      >
        Tokens
        <UIcon
          :name="getSortIcon('total_tokens')"
          class="size-3.5"
          :class="isSortActive('total_tokens') ? 'text-primary' : 'text-muted'"
        />
      </button>
    </template>

    <template #cost-header>
      <button
        class="flex items-center gap-1 hover:text-foreground transition-colors"
        @click="emit('sort', 'total_cost')"
      >
        Cost
        <UIcon
          :name="getSortIcon('total_cost')"
          class="size-3.5"
          :class="isSortActive('total_cost') ? 'text-primary' : 'text-muted'"
        />
      </button>
    </template>

    <template #lastActivity-header>
      <button
        class="flex items-center gap-1 hover:text-foreground transition-colors"
        @click="emit('sort', 'last_message_at')"
      >
        Last activity
        <UIcon
          :name="getSortIcon('last_message_at')"
          class="size-3.5"
          :class="isSortActive('last_message_at') ? 'text-primary' : 'text-muted'"
        />
      </button>
    </template>

    <!-- Cells -->
    <template #title-cell="{ row }">
      <div class="min-w-0 max-w-72">
        <p class="text-sm font-medium truncate">
          {{ row.original.title || 'Untitled' }}
        </p>
        <p class="text-[11px] text-muted truncate mt-0.5 tabular-nums">
          {{ row.original.id.slice(0, 8) }}…
        </p>
      </div>
    </template>

    <template #agent-cell="{ row }">
      <span class="text-sm truncate max-w-40 block">
        {{ row.original.agent_name || '—' }}
      </span>
    </template>

    <template #owner-cell="{ row }">
      <span class="text-xs text-muted truncate max-w-48 block">
        {{ row.original.user_email || row.original.user_id.slice(0, 8) }}
      </span>
    </template>

    <template #messages-cell="{ row }">
      <span class="text-sm tabular-nums">{{ formatNumber(row.original.message_count) }}</span>
    </template>

    <template #tokens-cell="{ row }">
      <span class="text-sm tabular-nums">{{ formatNumber(row.original.total_tokens) }}</span>
    </template>

    <template #cost-cell="{ row }">
      <span class="text-sm tabular-nums">${{ row.original.total_cost.toFixed(4) }}</span>
    </template>

    <template #lastActivity-cell="{ row }">
      <span class="text-xs text-muted">
        {{ row.original.last_message_at ? formatTimeAgo(row.original.last_message_at) : '—' }}
      </span>
    </template>

    <template #actions-cell="{ row }">
      <div class="flex items-center justify-end">
        <UTooltip text="View messages">
          <UButton
            icon="i-lucide-eye"
            size="xs"
            variant="ghost"
            color="neutral"
            @click="emit('viewDetail', row.original)"
          />
        </UTooltip>
      </div>
    </template>

    <template #empty>
      <div class="flex flex-col items-center justify-center py-12">
        <div class="flex items-center justify-center size-12 rounded-xl bg-muted/50 mb-3">
          <UIcon
            name="i-lucide-message-square-text"
            class="size-6 text-muted"
          />
        </div>
        <p class="text-sm font-medium">
          No chat sessions found
        </p>
        <p class="text-xs text-muted mt-1">
          Try adjusting your search or filters
        </p>
        <UButton
          v-if="hasActiveFilters"
          label="Clear all filters"
          variant="ghost"
          color="primary"
          size="sm"
          class="mt-3"
          @click="emit('clearFilters')"
        />
      </div>
    </template>
  </UTable>
</template>
