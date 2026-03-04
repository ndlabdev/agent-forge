<script setup lang="ts">
import type { ApiKey } from '~/types/api-key'
import { PROVIDER_LABELS } from '~/utils/constants'

defineProps<{
  apiKey: ApiKey
}>()

defineEmits<{
  toggle: []
  delete: []
}>()

function formatDate(dateStr: string) {
  return new Date(dateStr).toLocaleDateString('en-US', { month: 'short', day: 'numeric', year: 'numeric' })
}
</script>

<template>
  <div class="flex items-center justify-between gap-4 p-4 sm:p-5">
    <div class="flex items-center gap-3.5 min-w-0">
      <div
        class="flex items-center justify-center w-11 h-11 rounded-xl shrink-0 transition-colors"
        :class="apiKey.is_active ? 'bg-emerald-100 dark:bg-emerald-900/30' : 'bg-gray-100 dark:bg-gray-800'"
      >
        <UIcon
          name="i-lucide-key"
          class="w-5 h-5 transition-colors"
          :class="apiKey.is_active ? 'text-emerald-600 dark:text-emerald-400' : 'text-gray-400 dark:text-gray-500'"
        />
      </div>
      <div class="min-w-0">
        <div class="flex items-center gap-2">
          <span class="text-sm font-semibold font-mono tracking-wide">
            {{ apiKey.key_hint ?? '••••••' }}
          </span>
          <UBadge
            color="info"
            variant="subtle"
            size="sm"
          >
            {{ PROVIDER_LABELS[apiKey.provider] ?? apiKey.provider }}
          </UBadge>
          <UBadge
            :color="apiKey.is_active ? 'success' : 'neutral'"
            variant="subtle"
            size="sm"
          >
            {{ apiKey.is_active ? 'Active' : 'Disabled' }}
          </UBadge>
        </div>
        <div class="flex items-center gap-1.5 mt-1">
          <UIcon
            name="i-lucide-calendar"
            class="w-3 h-3 text-muted"
          />
          <span class="text-xs text-muted">
            Added {{ formatDate(apiKey.created_at) }}
          </span>
          <template v-if="apiKey.last_used_at">
            <span class="text-xs text-muted">&middot;</span>
            <UIcon
              name="i-lucide-activity"
              class="w-3 h-3 text-muted"
            />
            <span class="text-xs text-muted">
              Used {{ formatDate(apiKey.last_used_at) }}
            </span>
          </template>
        </div>
      </div>
    </div>

    <div class="flex items-center gap-1 shrink-0">
      <UTooltip :text="apiKey.is_active ? 'Disable' : 'Enable'">
        <UButton
          :icon="apiKey.is_active ? 'i-lucide-pause' : 'i-lucide-play'"
          size="sm"
          variant="ghost"
          color="neutral"
          @click="$emit('toggle')"
        />
      </UTooltip>

      <UTooltip text="Delete">
        <UButton
          icon="i-lucide-trash-2"
          size="sm"
          variant="ghost"
          color="error"
          @click="$emit('delete')"
        />
      </UTooltip>
    </div>
  </div>
</template>
