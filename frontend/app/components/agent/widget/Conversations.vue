<script setup lang="ts">
import { useWidgetConversationsQuery } from '~/queries/useWidgets'
import { useChatSessionQuery, useDeleteChatSessionMutation } from '~/queries/useChat'
import { queryKeys } from '~/queries/keys'
import { formatShortDate } from '~/utils/formatters'
import { getErrorMessage } from '~/utils/error'

const props = defineProps<{ agentId: string }>()

const toast = useToast()
const queryClient = useQueryClient()
const { data, isLoading, hasNextPage, fetchNextPage, isFetchingNextPage } = useWidgetConversationsQuery(() => props.agentId)
const conversations = computed(() => data.value?.pages.flatMap(p => p.data) ?? [])

// One conversation, read like any chat.
const openId = ref<string | null>(null)
const { data: detail, isLoading: detailLoading } = useChatSessionQuery(openId)
const messages = computed(() => detail.value?.data?.messages ?? [])

const deleteMutation = useDeleteChatSessionMutation()
async function remove(id: string) {
  try {
    await deleteMutation.mutateAsync(id)
    openId.value = null
    await queryClient.invalidateQueries({ queryKey: queryKeys.widgets.conversations(props.agentId) })
    toast.add({ title: 'Conversation deleted', color: 'success' })
  } catch (err: unknown) {
    toast.add({ title: 'Failed to delete', description: getErrorMessage(err), color: 'error' })
  }
}
</script>

<template>
  <div class="rounded-xl border border-default bg-default p-5 sm:p-6 space-y-4">
    <div class="flex items-center gap-3">
      <div class="flex items-center justify-center size-10 rounded-xl bg-sky-100 dark:bg-sky-900/30">
        <UIcon
          name="i-lucide-messages-square"
          class="size-5 text-sky-600 dark:text-sky-400"
        />
      </div>
      <div>
        <p class="text-sm font-semibold">
          Conversations
        </p>
        <p class="text-xs text-muted mt-0.5">
          What visitors asked, latest first. Visitors are told the site owner may read them.
        </p>
      </div>
    </div>

    <div
      v-if="isLoading"
      class="space-y-2"
    >
      <USkeleton
        v-for="n in 3"
        :key="n"
        class="h-12 rounded-lg"
      />
    </div>
    <p
      v-else-if="conversations.length === 0"
      class="text-xs text-muted"
    >
      No conversations yet.
    </p>
    <ul
      v-else
      class="divide-y divide-default rounded-lg border border-default"
      data-testid="widget-conversations"
    >
      <li
        v-for="c in conversations"
        :key="c.id"
      >
        <button
          type="button"
          class="w-full flex items-center justify-between gap-3 px-3 py-2.5 text-left hover:bg-muted/40"
          @click="openId = c.id"
        >
          <span class="text-sm truncate">{{ c.title }}</span>
          <span class="text-xs text-muted shrink-0">
            {{ Math.ceil(c.message_count / 2) }} turns · {{ formatShortDate(c.last_message_at) }}
          </span>
        </button>
      </li>
    </ul>
    <div
      v-if="hasNextPage"
      class="flex justify-center"
    >
      <UButton
        label="Show more"
        size="xs"
        variant="ghost"
        color="neutral"
        :loading="isFetchingNextPage"
        @click="fetchNextPage()"
      />
    </div>

    <UModal
      :open="!!openId"
      title="Conversation"
      :ui="{ content: 'sm:max-w-2xl' }"
      @update:open="(v: boolean) => { if (!v) openId = null }"
    >
      <template #body>
        <div
          v-if="detailLoading"
          class="space-y-2"
        >
          <USkeleton class="h-16 rounded-lg" />
          <USkeleton class="h-16 rounded-lg" />
        </div>
        <div
          v-else
          class="space-y-3"
          data-testid="widget-transcript"
        >
          <ChatMessageBubble
            v-for="m in messages"
            :key="m.id"
            :message="m"
          />
        </div>
      </template>
      <template #footer>
        <div class="flex w-full justify-between">
          <UButton
            label="Delete"
            icon="i-lucide-trash-2"
            color="error"
            variant="ghost"
            size="sm"
            :loading="deleteMutation.isPending.value"
            @click="openId && remove(openId)"
          />
          <UButton
            label="Close"
            color="neutral"
            variant="outline"
            size="sm"
            @click="openId = null"
          />
        </div>
      </template>
    </UModal>
  </div>
</template>
