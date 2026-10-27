<script setup lang="ts">
import type { NotificationOut, NotificationTone } from '~/types/notification'

/** One line of the list (docs/NOTIFICATIONS_PLAN.md, direction A): what kind,
 * what about — repeats as "×4" — and where it leads. Opening it marks it read;
 * its menu turns the kind off in the app. */
const props = defineProps<{ notification: NotificationOut, compact?: boolean }>()
const emit = defineEmits<{ read: [ids: string[]], mute: [kind: string, label: string] }>()

const TONE: Record<NotificationTone, string> = {
  error: 'bg-error/10 text-error',
  warning: 'bg-warning/10 text-warning',
  success: 'bg-success/10 text-success',
  info: 'bg-info/10 text-info',
  neutral: 'bg-elevated text-toned'
}
const n = computed(() => props.notification)
const linkTag = resolveComponent('NuxtLink')
const unread = computed(() => n.value.unread > 0)
const when = computed(() => new Date(n.value.created_at).toLocaleTimeString('en-US', { hour: 'numeric', minute: '2-digit' }))

function open() {
  if (unread.value) emit('read', n.value.ids)
}
const menu = computed(() => [[
  ...(unread.value ? [{ label: n.value.count > 1 ? 'Mark these read' : 'Mark read', icon: 'i-lucide-check', onSelect: () => emit('read', n.value.ids) }] : []),
  { label: `Turn off “${n.value.label}” in the app`, icon: 'i-lucide-bell-off', onSelect: () => emit('mute', n.value.event, n.value.label) }
]])
</script>

<template>
  <li
    class="flex items-start gap-3 px-4 py-3"
    :class="unread ? 'bg-primary/5' : ''"
    data-testid="notification"
  >
    <span
      class="flex items-center justify-center size-8 rounded-lg shrink-0 mt-0.5"
      :class="TONE[n.tone] ?? TONE.neutral"
      aria-hidden="true"
    >
      <UIcon
        :name="n.icon"
        class="size-4"
      />
    </span>

    <div class="flex-1 min-w-0">
      <p class="flex flex-wrap items-center gap-x-2 text-xs font-semibold text-toned">
        {{ n.label }}
        <span
          v-if="unread"
          class="size-2 rounded-full bg-primary"
        ><span class="sr-only">unread</span></span>
      </p>
      <component
        :is="n.link ? linkTag : 'p'"
        :to="n.link ?? undefined"
        class="block font-semibold leading-snug wrap-anywhere"
        :class="n.link ? 'hover:underline underline-offset-2' : ''"
        @click="open"
      >
        {{ n.title }}
        <span
          v-if="n.count > 1"
          class="ms-1 inline-block rounded-full bg-elevated px-2 text-xs font-semibold text-toned align-middle"
          :aria-label="`${n.count} times`"
        >×{{ n.count }}</span>
      </component>
      <p
        v-if="n.body && !compact"
        class="text-sm text-toned line-clamp-2 wrap-anywhere"
      >
        {{ n.body }}
      </p>
    </div>

    <div class="flex items-center gap-1 shrink-0">
      <span class="text-xs text-toned tabular-nums">{{ compact ? formatTimeAgo(n.created_at) : when }}</span>
      <UDropdownMenu
        v-if="!compact"
        :items="menu"
      >
        <UButton
          icon="i-lucide-ellipsis"
          color="neutral"
          variant="ghost"
          size="xs"
          :aria-label="`More for: ${n.title}`"
        />
      </UDropdownMenu>
    </div>
  </li>
</template>
