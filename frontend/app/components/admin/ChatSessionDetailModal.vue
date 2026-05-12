<script setup lang="ts">
import { useAdminChatSessionDetailQuery } from '~/queries/useAdmin'

const props = defineProps<{
  open: boolean
  sessionId: string | null
}>()

defineEmits<{
  close: []
}>()

const { data, isLoading } = useAdminChatSessionDetailQuery(
  computed(() => props.sessionId)
)
const session = computed(() => data.value?.data)

const infoItems = computed(() => {
  if (!session.value) return []
  return [
    { label: 'Agent', value: session.value.agent_name || session.value.agent_id },
    { label: 'Owner', value: session.value.user_email || session.value.user_id },
    { label: 'Messages', value: formatNumber(session.value.message_count) },
    { label: 'Tokens', value: formatNumber(session.value.total_tokens) },
    { label: 'Cost', value: `$${session.value.total_cost.toFixed(6)}` },
    { label: 'Last activity', value: session.value.last_message_at ? formatDateTimeFull(session.value.last_message_at) : '—' },
    { label: 'Created', value: formatDateTimeFull(session.value.created_at) },
    { label: 'Updated', value: formatDateTimeFull(session.value.updated_at) }
  ]
})
</script>

<template>
  <UModal
    :open="open"
    @close="$emit('close')"
  >
    <template #header>
      <div class="flex items-center gap-2 min-w-0">
        <UIcon
          name="i-lucide-message-square-text"
          class="size-4 text-muted shrink-0"
        />
        <h3 class="text-base font-semibold truncate">
          {{ session?.title || 'Chat session' }}
        </h3>
      </div>
    </template>

    <template #body>
      <div
        v-if="isLoading"
        class="space-y-3"
      >
        <USkeleton
          v-for="i in 6"
          :key="i"
          class="h-5 rounded"
        />
      </div>

      <div
        v-else-if="session"
        class="space-y-4"
      >
        <!-- Info grid -->
        <div class="grid grid-cols-2 gap-x-4 gap-y-2">
          <div
            v-for="item in infoItems"
            :key="item.label"
          >
            <p class="text-xs text-muted">
              {{ item.label }}
            </p>
            <p class="text-sm font-medium truncate">
              {{ item.value }}
            </p>
          </div>
        </div>

        <!-- Messages -->
        <div v-if="session.messages.length > 0">
          <p class="text-xs text-muted mb-1.5">
            Messages ({{ session.messages.length }})
          </p>
          <div class="space-y-2 max-h-96 overflow-y-auto rounded-lg bg-muted/20 p-3">
            <div
              v-for="m in session.messages"
              :key="m.id"
              class="rounded-md p-3 text-sm"
              :class="m.role === 'user'
                ? 'bg-primary-50 dark:bg-primary-950/30'
                : m.error
                  ? 'bg-red-50 dark:bg-red-950/30'
                  : 'bg-default border border-default'"
            >
              <div class="flex items-center justify-between mb-1 text-[11px] text-muted">
                <span class="font-medium uppercase tracking-wide flex items-center gap-1.5">
                  <UIcon
                    :name="m.role === 'user' ? 'i-lucide-user' : 'i-lucide-bot'"
                    class="size-3"
                  />
                  {{ m.role }}
                  <span class="text-muted/60">#{{ m.sequence }}</span>
                </span>
                <span class="tabular-nums">
                  {{ m.tokens > 0 ? `${m.tokens} tok · ` : '' }}{{ formatTimeAgo(m.created_at) }}
                </span>
              </div>
              <p class="whitespace-pre-wrap break-words text-default">
                {{ m.content || (m.error ? `Error: ${m.error}` : '(empty)') }}
              </p>
              <NuxtLink
                v-if="m.run_id"
                :to="`/admin/runs?run_id=${m.run_id}`"
                class="text-[11px] text-muted hover:text-primary mt-1.5 inline-flex items-center gap-1 underline-offset-2 hover:underline"
              >
                <UIcon
                  name="i-lucide-external-link"
                  class="size-3"
                />
                run {{ m.run_id.slice(0, 8) }}
              </NuxtLink>
            </div>
          </div>
        </div>

        <div
          v-else
          class="text-center py-6 text-sm text-muted"
        >
          No messages in this session yet.
        </div>
      </div>
    </template>

    <template #footer>
      <div class="flex justify-end">
        <UButton
          color="neutral"
          variant="outline"
          @click="$emit('close')"
        >
          Close
        </UButton>
      </div>
    </template>
  </UModal>
</template>
