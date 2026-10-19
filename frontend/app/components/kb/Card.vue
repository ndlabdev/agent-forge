<script setup lang="ts">
import type { KBOut } from '~/types/knowledge-base'

const props = defineProps<{ kb: KBOut }>()
defineEmits<{ delete: [id: string] }>()

const timeAgo = computed(() => formatTimeAgo(props.kb.created_at))
const sizeText = computed(() => formatFileSize(props.kb.total_size_bytes))
</script>

<template>
  <div class="group relative flex flex-col rounded-xl border border-gray-200 dark:border-gray-800 bg-white dark:bg-gray-900 transition-all hover:shadow-md hover:border-gray-300 dark:hover:border-gray-700">
    <!-- Header -->
    <div class="flex items-start gap-3 p-4 pb-3">
      <div class="flex items-center justify-center w-9 h-9 rounded-lg bg-primary-50 dark:bg-primary-950 shrink-0">
        <UIcon
          name="i-lucide-database"
          class="w-4.5 h-4.5 text-primary"
        />
      </div>

      <div class="flex-1 min-w-0">
        <NuxtLink
          :to="`/knowledge-bases/${kb.id}`"
          class="text-sm font-semibold truncate block hover:text-primary transition-colors"
        >
          {{ kb.name }}
        </NuxtLink>
        <div class="flex items-center gap-1.5 mt-1">
          <UBadge
            size="xs"
            color="success"
            variant="subtle"
          >
            {{ kb.total_documents }} doc{{ kb.total_documents !== 1 ? 's' : '' }}
          </UBadge>
          <UBadge
            v-if="kb.org_id"
            size="xs"
            color="warning"
            variant="subtle"
          >
            Organization
          </UBadge>
        </div>
      </div>

      <!-- Actions: yours; an organization's, for its owner and admins -->
      <div
        v-if="kb.can_manage !== false"
        class="flex items-center gap-0.5 shrink-0 opacity-0 group-hover:opacity-100 transition-opacity"
      >
        <UTooltip
          arrow
          text="Edit"
        >
          <UButton
            :to="`/knowledge-bases/${kb.id}`"
            icon="i-lucide-pencil"
            size="xs"
            color="neutral"
            variant="ghost"
            aria-label="Edit KB"
          />
        </UTooltip>
        <UTooltip
          arrow
          text="Delete"
        >
          <UButton
            icon="i-lucide-trash-2"
            size="xs"
            color="error"
            variant="ghost"
            aria-label="Delete KB"
            @click="$emit('delete', kb.id)"
          />
        </UTooltip>
      </div>
    </div>

    <!-- Description -->
    <div
      v-if="kb.description"
      class="px-4 pb-3"
    >
      <p class="text-xs text-muted line-clamp-2">
        {{ kb.description }}
      </p>
    </div>

    <!-- Footer -->
    <div class="flex items-center gap-4 px-4 py-2.5 border-t border-gray-100 dark:border-gray-800 text-xs text-muted mt-auto">
      <span>{{ sizeText }}</span>
      <UTooltip
        arrow
        :text="formatDateTime(kb.created_at)"
      >
        <span class="ml-auto">{{ timeAgo }}</span>
      </UTooltip>
    </div>
  </div>
</template>
