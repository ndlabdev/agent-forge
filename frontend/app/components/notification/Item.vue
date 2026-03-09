<script setup lang="ts">
import type { NotificationOut } from '~/types/notification'
import {
  NOTIFICATION_EVENT_COLORS,
  NOTIFICATION_EVENT_LABELS,
  NOTIFICATION_EVENT_ICONS,
  NOTIFICATION_EVENT_ICON_CLASSES
} from '~/utils/constants'

const props = defineProps<{
  notification: NotificationOut
}>()

const emit = defineEmits<{
  markRead: [id: string]
}>()

function handleClick() {
  if (!props.notification.is_read) {
    emit('markRead', props.notification.id)
  }
}
</script>

<template>
  <div
    class="flex items-start gap-3.5 px-4 sm:px-5 py-4 transition-colors"
    :class="[
      !notification.is_read
        ? 'bg-primary-50/40 dark:bg-primary-950/15 cursor-pointer hover:bg-primary-50/70 dark:hover:bg-primary-950/25'
        : 'hover:bg-muted/30'
    ]"
    @click="handleClick"
  >
    <!-- Event icon -->
    <div
      class="flex items-center justify-center size-9 rounded-lg shrink-0 mt-0.5"
      :class="NOTIFICATION_EVENT_ICON_CLASSES[notification.event] ?? 'text-muted bg-muted/50'"
    >
      <UIcon
        :name="NOTIFICATION_EVENT_ICONS[notification.event] ?? 'i-lucide-bell'"
        class="size-4.5"
      />
    </div>

    <!-- Content -->
    <div class="flex-1 min-w-0">
      <div class="flex items-center gap-2 mb-0.5">
        <p class="text-sm font-semibold truncate">
          {{ notification.title }}
        </p>
        <span
          v-if="!notification.is_read"
          class="size-2 rounded-full bg-primary shrink-0"
        />
      </div>
      <p class="text-xs text-muted line-clamp-2">
        {{ notification.body }}
      </p>
      <div class="flex items-center gap-2 mt-2">
        <UBadge
          :color="NOTIFICATION_EVENT_COLORS[notification.event] ?? 'neutral'"
          variant="subtle"
          size="xs"
        >
          {{ NOTIFICATION_EVENT_LABELS[notification.event] ?? notification.event }}
        </UBadge>
        <span class="text-[11px] text-muted tabular-nums">
          {{ formatTimeAgo(notification.created_at) }}
        </span>
      </div>
    </div>

    <!-- Action -->
    <NuxtLink
      v-if="notification.run_id"
      :to="`/runs/${notification.run_id}`"
      class="shrink-0 mt-0.5"
      @click.stop
    >
      <UButton
        icon="i-lucide-arrow-up-right"
        color="neutral"
        variant="ghost"
        size="xs"
        aria-label="View run"
      />
    </NuxtLink>
  </div>
</template>
