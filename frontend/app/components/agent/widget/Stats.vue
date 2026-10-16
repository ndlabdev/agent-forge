<script setup lang="ts">
import type { Widget } from '~/types/widget'
import { formatShortDate } from '~/utils/formatters'

defineProps<{
  widget: Widget
}>()

defineEmits<{
  regenerateKey: []
  toggle: []
  delete: []
}>()
</script>

<template>
  <div class="rounded-xl border border-default bg-default p-5 sm:p-6">
    <div class="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
      <div class="flex items-center gap-4">
        <div
          class="flex items-center justify-center size-12 rounded-xl shrink-0"
          :class="widget.is_active
            ? 'bg-indigo-100 dark:bg-indigo-900/30'
            : 'bg-muted/50'"
        >
          <UIcon
            name="i-lucide-globe"
            class="size-6"
            :class="widget.is_active
              ? 'text-indigo-600 dark:text-indigo-400'
              : 'text-muted'"
          />
        </div>
        <div>
          <div class="flex items-center gap-2">
            <h2 class="text-lg font-bold">
              Widget
            </h2>
            <UBadge
              :color="widget.is_active ? 'success' : 'neutral'"
              variant="subtle"
              size="xs"
            >
              {{ widget.is_active ? 'Active' : 'Disabled' }}
            </UBadge>
          </div>
          <div class="flex items-center gap-3 text-xs text-muted mt-1">
            <span :class="widget.messages_today >= widget.daily_limit ? 'text-error' : ''">
              {{ widget.messages_today }} / {{ widget.daily_limit }} messages today
            </span>
            <span>&middot;</span>
            <span>{{ widget.conversations }} conversations</span>
            <span>&middot;</span>
            <UTooltip text="Seen in the last 90 days">
              <span>{{ widget.visitors }} visitors</span>
            </UTooltip>
            <template v-if="widget.last_conversation_at">
              <span>&middot;</span>
              <span>Last: {{ formatShortDate(widget.last_conversation_at) }}</span>
            </template>
            <span>&middot;</span>
            <span>Created {{ formatShortDate(widget.created_at) }}</span>
          </div>
        </div>
      </div>

      <div class="flex items-center gap-1.5">
        <UTooltip text="Regenerate widget key">
          <UButton
            icon="i-lucide-refresh-cw"
            size="sm"
            variant="ghost"
            color="neutral"
            @click="$emit('regenerateKey')"
          />
        </UTooltip>
        <UTooltip :text="widget.is_active ? 'Disable' : 'Enable'">
          <UButton
            :icon="widget.is_active ? 'i-lucide-pause' : 'i-lucide-play'"
            size="sm"
            variant="ghost"
            color="neutral"
            @click="$emit('toggle')"
          />
        </UTooltip>
        <UTooltip text="Delete widget">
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
  </div>
</template>
