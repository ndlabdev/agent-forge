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
  <button
    class="w-full text-left px-3 py-2 rounded-md group transition-colors flex items-start gap-2"
    :class="active
      ? 'bg-primary-50 dark:bg-primary-950/40 text-primary'
      : 'hover:bg-elevated'"
    @click="emit('select')"
  >
    <UIcon
      :name="active ? 'i-lucide-message-square-text' : 'i-lucide-message-square'"
      class="size-4 mt-0.5 shrink-0"
    />
    <div class="flex-1 min-w-0">
      <div class="text-sm font-medium truncate">
        {{ session.title }}
      </div>
      <div class="text-[11px] text-muted truncate">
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
      @click.stop
    >
      <UButton
        icon="i-lucide-more-horizontal"
        size="xs"
        variant="ghost"
        color="neutral"
        class="opacity-0 group-hover:opacity-100"
        :aria-label="`Session actions for ${session.title}`"
        @click.stop
      />
    </UDropdownMenu>
  </button>
</template>
