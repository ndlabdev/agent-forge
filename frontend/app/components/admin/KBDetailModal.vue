<script setup lang="ts">
import { useAdminKBDetailQuery } from '~/queries/useAdmin'

const props = defineProps<{
  open: boolean
  kbId: string | null
}>()

defineEmits<{
  close: []
}>()

const { data, isLoading } = useAdminKBDetailQuery(
  computed(() => props.kbId ?? '')
)
const kb = computed(() => data.value?.data)

const infoItems = computed(() => {
  if (!kb.value) return []
  return [
    { label: 'Owner', value: kb.value.owner_email },
    { label: 'Status', value: kb.value.is_active ? 'Active' : 'Inactive' },
    { label: 'Documents', value: `${formatNumber(kb.value.total_documents)} ready${kb.value.documents_processing ? ` · ${kb.value.documents_processing} processing` : ''}${kb.value.documents_failed ? ` · ${kb.value.documents_failed} failed` : ''}` },
    { label: 'Size', value: formatFileSize(kb.value.total_size_bytes) },
    { label: 'Created', value: formatDateTimeFull(kb.value.created_at) },
    { label: 'Updated', value: kb.value.updated_at ? formatDateTimeFull(kb.value.updated_at) : '-' }
  ]
})
</script>

<template>
  <UModal
    :open="open"
    @close="$emit('close')"
  >
    <template #header>
      <div class="flex items-center gap-2">
        <h3 class="text-base font-semibold truncate">
          {{ kb?.name || 'Knowledge Base Details' }}
        </h3>
        <UBadge
          v-if="kb"
          :color="kb.is_active ? 'success' : 'error'"
          variant="subtle"
          size="xs"
        >
          {{ kb.is_active ? 'Active' : 'Inactive' }}
        </UBadge>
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
        v-else-if="kb"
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

        <!-- Description -->
        <div v-if="kb.description">
          <p class="text-xs text-muted mb-1">
            Description
          </p>
          <div class="rounded-lg bg-muted/30 p-3 text-sm whitespace-pre-wrap break-words max-h-32 overflow-y-auto">
            {{ kb.description }}
          </div>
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
