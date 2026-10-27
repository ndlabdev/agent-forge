<script setup lang="ts">
import type { NotificationFilters, NotificationOut } from '~/types/notification'
import { useMarkReadMutation, useMuteKindMutation, useNotificationsQuery } from '~/queries/useNotifications'
import { getErrorMessage } from '~/utils/error'

/** The list, a section a day (in your time zone), repeats put together. */
const props = defineProps<{ filters: NotificationFilters }>()
const emit = defineEmits<{ clear: [] }>()

const toast = useToast()
const q = useNotificationsQuery(() => props.filters)
const items = computed(() => q.data.value?.pages.flatMap(p => p.data) ?? [])
const filtered = computed(() => !!(props.filters.group || props.filters.kind || props.filters.agent_id
  || props.filters.q?.trim() || props.filters.unread_only))

function dayLabel(day: string): string {
  const today = new Date()
  const iso = (d: Date) => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`
  const yesterday = new Date(today.getTime() - 86_400_000)
  const date = new Date(`${day}T12:00:00`)
  const named = date.toLocaleDateString('en-US', { weekday: 'short', month: 'short', day: 'numeric' })
  if (day === iso(today)) return `Today · ${named}`
  if (day === iso(yesterday)) return `Yesterday · ${named}`
  return named
}
const days = computed(() => {
  const out: { day: string, label: string, items: NotificationOut[] }[] = []
  for (const n of items.value) {
    const last = out[out.length - 1]
    if (last && last.day === n.day) last.items.push(n)
    else out.push({ day: n.day, label: dayLabel(n.day), items: [n] })
  }
  return out
})

const markRead = useMarkReadMutation()
const mute = useMuteKindMutation()
async function onRead(ids: string[]) {
  try {
    await markRead.mutateAsync(ids)
  } catch (err: unknown) {
    toast.add({ title: 'Couldn\'t mark it read', description: getErrorMessage(err, ''), color: 'error' })
  }
}
async function onMute(kind: string, label: string) {
  try {
    await mute.mutateAsync({ kind, muted: true })
    toast.add({
      title: `“${label}” turned off in the app`,
      description: 'Settings › Notifications turns it back on.',
      color: 'success',
      actions: [{ label: 'Undo', color: 'neutral', variant: 'outline', onClick: () => { mute.mutate({ kind, muted: false }) } }]
    })
  } catch (err: unknown) {
    toast.add({ title: 'Couldn\'t turn it off', description: getErrorMessage(err, ''), color: 'error' })
  }
}
</script>

<template>
  <div
    v-if="q.isLoading.value"
    class="space-y-2"
    aria-busy="true"
  >
    <USkeleton
      v-for="i in 5"
      :key="i"
      class="h-16 rounded-xl"
    />
  </div>

  <UEmpty
    v-else-if="!items.length && filtered"
    icon="i-lucide-search-x"
    :title="filters.unread_only ? 'Nothing unread here' : 'Nothing matches'"
    description="Try another group, agent or word."
    :actions="[{ label: 'Show everything', color: 'neutral', variant: 'outline', onClick: () => emit('clear') }]"
  />
  <UEmpty
    v-else-if="!items.length"
    icon="i-lucide-bell"
    title="No notifications"
    description="You'll hear here when a run fails, a tool waits for your approval, an alert goes off, or something your agents use changes."
  />

  <div
    v-else
    class="space-y-5"
  >
    <section
      v-for="d in days"
      :key="d.day"
      :aria-label="d.label"
      class="space-y-2"
    >
      <h2 class="text-xs font-semibold uppercase tracking-wide text-toned">
        {{ d.label }}
      </h2>
      <ul class="rounded-xl border border-default divide-y divide-default overflow-hidden">
        <NotificationItem
          v-for="n in d.items"
          :key="n.id"
          :notification="n"
          @read="onRead"
          @mute="onMute"
        />
      </ul>
    </section>
    <UButton
      v-if="q.hasNextPage.value"
      color="neutral"
      variant="outline"
      size="sm"
      :loading="q.isFetchingNextPage.value"
      label="Show older"
      @click="q.fetchNextPage()"
    />
  </div>
</template>
