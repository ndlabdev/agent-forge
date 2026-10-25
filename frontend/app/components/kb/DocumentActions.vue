<script setup lang="ts">
import type { KBDocumentOut } from '~/types/knowledge-base'
import { kbError } from '~/utils/kb'

/** What can be done with one document: view its passages; a failed or stuck
 * one, process it again (its file is still there) or upload it again; delete. */
const props = defineProps<{ doc: KBDocumentOut, canManage?: boolean, working?: boolean }>()
defineEmits<{ view: [], reprocess: [], replace: [], delete: [] }>()

const failed = computed(() => props.doc.status === 'error')
const fix = computed(() => props.doc.stuck ? 'reprocess' : failed.value ? kbError(props.doc).fix : null)
const busy = computed(() => (props.doc.status === 'pending' || props.doc.status === 'processing') && !props.doc.stuck)
</script>

<template>
  <div class="flex flex-wrap items-center justify-end gap-1">
    <UButton
      v-if="doc.status === 'ready'"
      size="xs"
      color="neutral"
      variant="ghost"
      icon="i-lucide-eye"
      label="View"
      :aria-label="`View ${doc.filename}`"
      @click="$emit('view')"
    />
    <template v-if="canManage">
      <UButton
        v-if="fix === 'reprocess'"
        size="xs"
        color="neutral"
        variant="outline"
        icon="i-lucide-refresh-cw"
        label="Process again"
        :aria-label="`Process ${doc.filename} again`"
        :loading="working"
        @click="$emit('reprocess')"
      />
      <UButton
        v-if="fix || doc.status === 'ready'"
        size="xs"
        color="neutral"
        :variant="fix === 'replace' ? 'outline' : 'ghost'"
        icon="i-lucide-upload"
        :label="fix ? 'Upload again' : 'Replace'"
        :aria-label="`${fix ? 'Upload again' : 'Replace'}: ${doc.filename}`"
        :loading="working && fix !== 'reprocess'"
        :disabled="busy"
        @click="$emit('replace')"
      />
      <UButton
        size="xs"
        color="error"
        variant="ghost"
        icon="i-lucide-trash-2"
        :aria-label="`Delete ${doc.filename}`"
        @click="$emit('delete')"
      />
    </template>
  </div>
</template>
