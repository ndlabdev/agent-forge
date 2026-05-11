<script setup lang="ts">
import { formatTimeAgo } from '~/utils/formatters'

definePageMeta({ layout: 'admin', middleware: 'admin' })

interface AdminChatSession {
  id: string
  agent_id: string
  agent_name: string | null
  user_id: string
  user_email: string | null
  title: string
  message_count: number
  total_tokens: number
  total_cost: number
  last_message_at: string | null
  created_at: string
  updated_at: string
}

interface AdminChatMessage {
  id: string
  sequence: number
  role: string
  content: string
  run_id: string | null
  tokens: number
  cost: number
  error: string | null
  created_at: string
}

interface AdminChatSessionDetail extends AdminChatSession {
  messages: AdminChatMessage[]
}

const { api } = useApi()
const search = ref('')
const page = ref(1)
const limit = 20

const { data, isLoading, refetch } = useQuery({
  queryKey: computed(() => ['admin', 'chat-sessions', search.value, page.value]),
  queryFn: () => {
    const params = new URLSearchParams({ page: String(page.value), limit: String(limit) })
    if (search.value.trim()) params.set('search', search.value.trim())
    return api<{ data: AdminChatSession[], total: number }>(`/admin/chat/sessions?${params}`)
  }
})

const sessions = computed(() => data.value?.data ?? [])
const total = computed(() => data.value?.total ?? 0)

const selectedId = ref<string | null>(null)
const detail = ref<AdminChatSessionDetail | null>(null)
const detailLoading = ref(false)

async function openDetail(id: string) {
  selectedId.value = id
  detailLoading.value = true
  try {
    const res = await api<{ data: AdminChatSessionDetail }>(`/admin/chat/sessions/${id}`)
    detail.value = res.data
  } finally {
    detailLoading.value = false
  }
}

function closeDetail() {
  selectedId.value = null
  detail.value = null
}

function relTime(t: string | null) {
  if (!t) return '—'
  try {
    return formatTimeAgo(t)
  } catch {
    return t
  }
}
</script>

<template>
  <div>
    <UDashboardPanel id="admin-chat-sessions">
      <template #header>
        <UDashboardNavbar title="Chat Sessions">
          <template #leading>
            <UDashboardSidebarCollapse />
          </template>
        </UDashboardNavbar>
      </template>

      <template #body>
        <div class="space-y-4">
          <div class="flex items-center gap-2">
            <UInput
              v-model="search"
              placeholder="Search by title or owner email"
              icon="i-lucide-search"
              class="max-w-md"
              @keydown.enter="refetch()"
            />
            <UButton
              color="neutral"
              variant="outline"
              @click="refetch()"
            >
              Refresh
            </UButton>
          </div>

          <UTable
            :loading="isLoading"
            :data="sessions"
            :columns="[
              { accessorKey: 'title', header: 'Title' },
              { accessorKey: 'agent_name', header: 'Agent' },
              { accessorKey: 'user_email', header: 'Owner' },
              { accessorKey: 'message_count', header: 'Msgs' },
              { accessorKey: 'total_tokens', header: 'Tokens' },
              { accessorKey: 'total_cost', header: 'Cost' },
              { accessorKey: 'last_message_at', header: 'Last activity' },
              { id: 'actions' }
            ]"
          >
            <template #title-cell="{ row }">
              <span class="font-medium">{{ row.original.title }}</span>
            </template>
            <template #total_cost-cell="{ row }">
              ${{ row.original.total_cost.toFixed(4) }}
            </template>
            <template #last_message_at-cell="{ row }">
              <span class="text-xs text-muted">{{ relTime(row.original.last_message_at) }}</span>
            </template>
            <template #actions-cell="{ row }">
              <UButton
                size="xs"
                variant="ghost"
                icon="i-lucide-eye"
                @click="openDetail(row.original.id)"
              >
                View
              </UButton>
            </template>
          </UTable>

          <div
            v-if="total > limit"
            class="flex justify-between items-center text-sm text-muted"
          >
            <span>{{ total }} sessions</span>
            <UPagination
              v-model:page="page"
              :total="total"
              :page-count="limit"
            />
          </div>
        </div>
      </template>
    </UDashboardPanel>

    <UModal
      :open="!!selectedId"
      :title="detail?.title ?? 'Chat session'"
      @update:open="(v) => !v && closeDetail()"
    >
      <template #body>
        <div
          v-if="detailLoading"
          class="text-center text-muted py-8"
        >
          Loading…
        </div>
        <div
          v-else-if="detail"
          class="space-y-4"
        >
          <div class="grid grid-cols-2 gap-3 text-xs">
            <div>
              <span class="text-muted">Agent:</span> {{ detail.agent_name }}
            </div>
            <div>
              <span class="text-muted">Owner:</span> {{ detail.user_email }}
            </div>
            <div>
              <span class="text-muted">Messages:</span> {{ detail.message_count }}
            </div>
            <div>
              <span class="text-muted">Tokens:</span> {{ detail.total_tokens }}
            </div>
            <div>
              <span class="text-muted">Cost:</span> ${{ detail.total_cost.toFixed(6) }}
            </div>
            <div>
              <span class="text-muted">Created:</span> {{ relTime(detail.created_at) }}
            </div>
          </div>
          <USeparator />
          <div class="space-y-3 max-h-96 overflow-y-auto">
            <div
              v-for="m in detail.messages"
              :key="m.id"
              class="rounded-md p-3 text-sm"
              :class="m.role === 'user' ? 'bg-primary-50 dark:bg-primary-950/30' : 'bg-elevated'"
            >
              <div class="flex items-center justify-between mb-1 text-xs text-muted">
                <span class="font-medium uppercase tracking-wide">{{ m.role }}</span>
                <span>{{ m.tokens }} tok · {{ relTime(m.created_at) }}</span>
              </div>
              <p class="whitespace-pre-wrap break-words">
                {{ m.content || (m.error ? `Error: ${m.error}` : '...') }}
              </p>
            </div>
          </div>
        </div>
      </template>
    </UModal>
  </div>
</template>
