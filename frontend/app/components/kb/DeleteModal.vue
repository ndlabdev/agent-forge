<script setup lang="ts">
import type { KBOut } from '~/types/knowledge-base'
import { useDeleteKBMutation } from '~/queries/useKnowledgeBases'

const props = defineProps<{
  kb: KBOut | null
}>()

const emit = defineEmits<{
  close: []
}>()

const toast = useToast()
const deleteMutation = useDeleteKBMutation()

const isOpen = computed(() => !!props.kb)

async function onConfirm() {
  if (!props.kb) return
  try {
    await deleteMutation.mutateAsync(props.kb.id)
    toast.add({ title: 'Knowledge base deleted', color: 'success' })
    emit('close')
  } catch (err: unknown) {
    const msg = getErrorMessage(err, 'Failed to delete knowledge base.')
    toast.add({ title: 'Error', description: msg, color: 'error' })
  }
}
</script>

<template>
  <UModal
    :open="isOpen"
    @close="$emit('close')"
  >
    <template #header>
      <div class="flex items-center gap-2">
        <UIcon
          name="i-lucide-trash-2"
          class="w-5 h-5 text-error"
        />
        <h3 class="text-base font-semibold">
          Delete Knowledge Base
        </h3>
      </div>
    </template>

    <template #body>
      <p class="text-sm text-muted">
        Are you sure you want to delete <strong>{{ kb?.name }}</strong>?
        This will permanently remove all documents, embeddings, and agent associations.
      </p>
    </template>

    <template #footer>
      <div class="flex justify-end gap-3">
        <UButton
          color="neutral"
          variant="outline"
          @click="$emit('close')"
        >
          Cancel
        </UButton>
        <UButton
          color="error"
          :loading="deleteMutation.isPending.value"
          @click="onConfirm"
        >
          Delete
        </UButton>
      </div>
    </template>
  </UModal>
</template>
