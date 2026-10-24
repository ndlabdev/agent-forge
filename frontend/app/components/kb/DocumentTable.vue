<script setup lang="ts">
import type { KBDocumentOut } from '~/types/knowledge-base'
import { useDeleteKBDocumentMutation } from '~/queries/useKnowledgeBases'

const props = defineProps<{
  documents: KBDocumentOut[]
  loading?: boolean
  /** You may delete documents (yours; an organization's: its owner or an admin). */
  canManage?: boolean
  kbId: string
}>()

const toast = useToast()
const deleteMutation = useDeleteKBDocumentMutation(() => props.kbId)

// Deleting removes the file and its passages: asked first.
const confirming = ref<KBDocumentOut | null>(null)
async function onDelete() {
  const doc = confirming.value
  if (!doc) return
  try {
    await deleteMutation.mutateAsync(doc.id)
    toast.add({ title: `${doc.filename} deleted`, color: 'success' })
  } catch (err: unknown) {
    const msg = getErrorMessage(err, 'Failed to delete document.')
    toast.add({ title: 'Error', description: msg, color: 'error' })
  } finally {
    confirming.value = null
  }
}

const statusConfig: Record<string, { color: string, icon: string, label: string }> = {
  pending: { color: 'warning', icon: 'i-lucide-clock', label: 'Pending' },
  processing: { color: 'info', icon: 'i-lucide-loader-2', label: 'Processing' },
  ready: { color: 'success', icon: 'i-lucide-check-circle', label: 'Ready' },
  error: { color: 'error', icon: 'i-lucide-alert-circle', label: 'Error' }
}

const fileTypeIcon: Record<string, string> = {
  'application/pdf': 'i-lucide-file-text',
  'text/plain': 'i-lucide-file-text',
  'text/csv': 'i-lucide-file-spreadsheet',
  'text/markdown': 'i-lucide-file-code'
}
</script>

<template>
  <!-- Loading -->
  <div
    v-if="loading"
    class="space-y-3"
  >
    <USkeleton
      v-for="i in 3"
      :key="i"
      class="h-14 rounded-lg"
    />
  </div>

  <!-- Empty -->
  <div
    v-else-if="documents.length === 0"
    class="text-center py-8"
  >
    <UIcon
      name="i-lucide-file-text"
      class="w-8 h-8 text-muted mx-auto mb-2"
    />
    <p class="text-sm text-muted">
      No documents uploaded yet
    </p>
  </div>

  <!-- Document list -->
  <div
    v-else
    class="space-y-2"
  >
    <div
      v-for="doc in documents"
      :key="doc.id"
      class="flex items-center gap-3 p-3 sm:p-4 rounded-lg border border-gray-200 dark:border-gray-800 bg-white dark:bg-gray-900"
    >
      <!-- File icon -->
      <UIcon
        :name="fileTypeIcon[doc.content_type] ?? 'i-lucide-file'"
        class="w-5 h-5 text-muted shrink-0"
      />

      <!-- File info -->
      <div class="flex-1 min-w-0">
        <p class="text-sm font-medium truncate">
          {{ doc.filename }}
        </p>
        <div class="flex items-center gap-2 mt-0.5">
          <span class="text-xs text-muted">{{ formatFileSize(doc.size_bytes) }}</span>
          <span
            v-if="doc.chunk_count > 0"
            class="text-xs text-muted"
          >
            {{ doc.chunk_count }} passage{{ doc.chunk_count === 1 ? '' : 's' }}
          </span>
        </div>
      </div>

      <!-- Status badge -->
      <UTooltip
        v-if="doc.error_message && doc.status === 'error'"
        :text="doc.error_message"
        arrow
      >
        <UBadge
          size="xs"
          color="error"
          variant="subtle"
        >
          <UIcon
            name="i-lucide-alert-circle"
            class="w-3 h-3 mr-1"
          />
          Error
        </UBadge>
      </UTooltip>
      <UBadge
        v-else
        size="xs"
        :color="(statusConfig[doc.status]?.color ?? 'neutral') as any"
        variant="subtle"
      >
        <UIcon
          :name="statusConfig[doc.status]?.icon ?? 'i-lucide-circle'"
          class="w-3 h-3 mr-1"
          :class="doc.status === 'processing' ? 'animate-spin' : ''"
        />
        {{ statusConfig[doc.status]?.label ?? doc.status }}
      </UBadge>

      <!-- Delete -->
      <UTooltip
        v-if="canManage !== false"
        arrow
        text="Delete document"
      >
        <UButton
          icon="i-lucide-trash-2"
          size="xs"
          color="error"
          variant="ghost"
          :aria-label="`Delete ${doc.filename}`"
          @click="confirming = doc"
        />
      </UTooltip>
    </div>
  </div>
  <CommonConfirmModal
    :open="!!confirming"
    :title="`Delete ${confirming?.filename ?? 'this document'}?`"
    description="Its file and its passages are removed: agents no longer find them. This can't be undone."
    confirm-label="Delete document"
    :loading="deleteMutation.isPending.value"
    @close="confirming = null"
    @confirm="onDelete"
  />
</template>
