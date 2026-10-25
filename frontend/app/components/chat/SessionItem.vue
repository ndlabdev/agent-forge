<script setup lang="ts">
import { formatTimeAgo } from '~/utils/formatters'
import type { ChatSession } from '~/types/chat'

const props = defineProps<{
  session: ChatSession
  active: boolean
  /** Someone else's (you manage the agent): no rename or delete. */
  readOnly?: boolean
}>()

const emit = defineEmits<{
  select: []
  delete: []
  rename: []
}>()

const timeAgo = computed(() => {
  const t = props.session.last_message_at ?? props.session.updated_at
  try {
    return formatTimeAgo(t)
  } catch {
    return ''
  }
})
</script>

<template>
  <!-- The row selects the conversation (its button covers the row); the
       actions sit above it, a button of their own — not one inside another. -->
  <div
    class="relative w-full px-3 py-2 rounded-md group transition-colors flex items-start gap-2 focus-within:ring-2 focus-within:ring-primary"
    :class="active
      ? 'bg-primary-50 dark:bg-primary-950/40'
      : 'hover:bg-elevated'"
  >
    <UIcon
      :name="active ? 'i-lucide-message-square-text' : 'i-lucide-message-square'"
      class="size-4 mt-0.5 shrink-0"
      :class="active ? 'text-primary-700 dark:text-primary-300' : 'text-toned'"
    />
    <div class="flex-1 min-w-0">
      <button
        type="button"
        class="block w-full text-left text-sm font-medium truncate after:absolute after:inset-0 after:rounded-md focus:outline-none"
        :class="active ? 'text-primary-800 dark:text-primary-200' : ''"
        :aria-current="active ? 'true' : undefined"
        @click="emit('select')"
      >
        {{ session.title }}
      </button>
      <div class="text-xs text-toned truncate">
        <template v-if="session.chat_by">
          {{ session.chat_by }} ·
        </template>{{ session.message_count }} msg · {{ timeAgo }}
      </div>
    </div>
    <UDropdownMenu
      v-if="!readOnly"
      :items="[[
        { label: 'Rename', icon: 'i-lucide-pencil', onSelect: () => emit('rename') },
        { label: 'Delete', icon: 'i-lucide-trash-2', color: 'error' as const, onSelect: () => emit('delete') }
      ]]"
      :popper="{ placement: 'bottom-end' }"
    >
      <UButton
        icon="i-lucide-more-horizontal"
        size="xs"
        variant="ghost"
        color="neutral"
        class="relative z-10 opacity-0 group-hover:opacity-100 group-focus-within:opacity-100 focus-visible:opacity-100"
        :aria-label="`Session actions for ${session.title}`"
      />
    </UDropdownMenu>
  </div>
</template>
