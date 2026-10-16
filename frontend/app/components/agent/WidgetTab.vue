<script setup lang="ts">
import type { WidgetConfig } from '~/types/widget'
import { useWidgetQuery, useCreateWidgetMutation, useUpdateWidgetMutation, useDeleteWidgetMutation, useRegenerateWidgetKeyMutation } from '~/queries/useWidgets'
import { useUserQuery } from '~/queries/useUser'
import { getErrorMessage } from '~/utils/error'

const props = defineProps<{ agentId: string }>()

const toast = useToast()

// ── Tier gate ───────────────────────────────────────────────
const { data: userData } = useUserQuery()
const userTier = computed(() => userData.value?.data?.tier ?? 'free')
const tierBlocked = computed(() => userTier.value === 'free')

const agentIdGetter = () => props.agentId
const { data, isLoading } = useWidgetQuery(agentIdGetter)
const createMutation = useCreateWidgetMutation(agentIdGetter)
const updateMutation = useUpdateWidgetMutation(agentIdGetter)
const deleteMutation = useDeleteWidgetMutation(agentIdGetter)
const regenerateMutation = useRegenerateWidgetKeyMutation(agentIdGetter)

const widget = computed(() => data.value?.data ?? null)

const DEFAULT_CONFIG: WidgetConfig = {
  primary_color: '#6366f1',
  position: 'bottom-right',
  welcome_message: 'Hi! How can I help you?',
  placeholder_text: 'Type a message...',
  title: 'Chat',
  logo_url: null,
  starters: [],
  language: 'en',
  show_sources: false
}

// Confirm modal
const showConfirm = ref(false)
const confirmAction = ref<'delete' | 'regenerate' | null>(null)

function openConfirm(action: 'delete' | 'regenerate') {
  confirmAction.value = action
  showConfirm.value = true
}

async function handleCreate(config: WidgetConfig, domains: string[]) {
  try {
    await createMutation.mutateAsync({ config, allowed_domains: domains })
    toast.add({ title: 'Widget created', description: 'Your embed widget is ready to use.', color: 'success' })
  } catch (err: unknown) {
    toast.add({ title: 'Failed to create widget', description: getErrorMessage(err), color: 'error' })
  }
}

async function handleUpdate(config: WidgetConfig, domains: string[]) {
  try {
    await updateMutation.mutateAsync({ config, allowed_domains: domains })
    toast.add({ title: 'Widget updated', color: 'success' })
  } catch (err: unknown) {
    toast.add({ title: 'Failed to update', description: getErrorMessage(err), color: 'error' })
  }
}

async function handleVisitorAccess(visitorTools: string[], dailyLimit: number) {
  try {
    await updateMutation.mutateAsync({ visitor_tools: visitorTools, daily_limit: dailyLimit })
    toast.add({ title: 'Saved', color: 'success' })
  } catch (err: unknown) {
    toast.add({ title: 'Failed to save', description: getErrorMessage(err), color: 'error' })
  }
}

async function handleToggle() {
  if (!widget.value) return
  try {
    await updateMutation.mutateAsync({ is_active: !widget.value.is_active })
    toast.add({ title: widget.value.is_active ? 'Widget disabled' : 'Widget enabled', color: 'success' })
  } catch (err: unknown) {
    toast.add({ title: 'Error', description: getErrorMessage(err), color: 'error' })
  }
}

async function handleConfirm() {
  try {
    if (confirmAction.value === 'delete') {
      await deleteMutation.mutateAsync()
      toast.add({ title: 'Widget deleted', color: 'success' })
    } else if (confirmAction.value === 'regenerate') {
      await regenerateMutation.mutateAsync()
      toast.add({ title: 'Widget key regenerated', description: 'Update the embed code on your website.', color: 'success' })
    }
  } catch (err: unknown) {
    toast.add({ title: 'Error', description: getErrorMessage(err), color: 'error' })
  } finally {
    showConfirm.value = false
  }
}

const confirmTitle = computed(() => confirmAction.value === 'delete' ? 'Delete Widget' : 'Regenerate Key')
const confirmDesc = computed(() =>
  confirmAction.value === 'delete'
    ? 'This will permanently remove the widget. All existing embed codes will stop working.'
    : 'This will generate a new widget key. You must update the embed code on your website.'
)
</script>

<template>
  <!-- Tier gate -->
  <div
    v-if="tierBlocked"
    class="flex flex-col items-center justify-center gap-3 rounded-xl border border-default bg-muted/20 p-8 text-center"
  >
    <UIcon
      name="i-lucide-lock"
      class="size-8 text-muted"
    />
    <div>
      <p class="text-sm font-semibold">
        Upgrade to Pro
      </p>
      <p class="text-xs text-muted mt-1">
        Embed this agent as a chat widget on your website.
      </p>
    </div>
    <UButton
      to="/settings/billing"
      size="sm"
      color="primary"
    >
      View Plans
    </UButton>
  </div>

  <div
    v-else
    class="space-y-4 pb-2"
  >
    <!-- Loading -->
    <div
      v-if="isLoading"
      class="space-y-4"
    >
      <USkeleton class="h-24 rounded-xl" />
      <USkeleton class="h-64 rounded-xl" />
    </div>

    <template v-else-if="widget">
      <!-- Stats & Controls -->
      <AgentWidgetStats
        :widget="widget"
        @toggle="handleToggle"
        @regenerate-key="openConfirm('regenerate')"
        @delete="openConfirm('delete')"
      />

      <!-- Embed Code -->
      <AgentWidgetEmbedCode
        :widget-key="widget.widget_key"
        :is-active="widget.is_active"
      />

      <!-- What visitors see -->
      <AgentWidgetPreview
        v-if="widget.is_active"
        :widget-key="widget.widget_key"
        :updated-at="widget.updated_at"
      />

      <!-- Visitors' conversations -->
      <AgentWidgetConversations :agent-id="agentId" />

      <!-- What visitors can do -->
      <AgentWidgetVisitorAccess
        :widget="widget"
        :loading="updateMutation.isPending.value"
        @save="handleVisitorAccess"
      />

      <!-- Config Form -->
      <AgentWidgetConfigForm
        :config="widget.config"
        :allowed-domains="widget.allowed_domains"
        :loading="updateMutation.isPending.value"
        @save="handleUpdate"
      />
    </template>

    <!-- Empty: Create Widget -->
    <div
      v-else
      class="space-y-4"
    >
      <div class="rounded-xl border border-dashed border-default p-8 sm:p-12 text-center">
        <div class="flex items-center justify-center size-12 rounded-xl bg-muted/50 mx-auto">
          <UIcon
            name="i-lucide-globe"
            class="size-6 text-muted"
          />
        </div>
        <p class="text-sm font-medium mt-4">
          No widget configured
        </p>
        <p class="text-xs text-muted mt-1 max-w-sm mx-auto">
          Create an embeddable chat widget to let your website visitors interact with this agent directly.
        </p>
      </div>

      <!-- Create form -->
      <AgentWidgetConfigForm
        :config="DEFAULT_CONFIG"
        :allowed-domains="[]"
        :loading="createMutation.isPending.value"
        @save="handleCreate"
      />
    </div>

    <!-- Confirm Modal -->
    <CommonConfirmModal
      :open="showConfirm"
      :title="confirmTitle"
      :description="confirmDesc"
      :confirm-label="confirmAction === 'delete' ? 'Delete' : 'Regenerate'"
      :confirm-color="confirmAction === 'delete' ? 'error' : 'primary'"
      :icon="confirmAction === 'delete' ? 'i-lucide-trash-2' : 'i-lucide-refresh-cw'"
      :loading="deleteMutation.isPending.value || regenerateMutation.isPending.value"
      @close="showConfirm = false"
      @confirm="handleConfirm"
      @after:leave="confirmAction = null"
    />
  </div>
</template>
