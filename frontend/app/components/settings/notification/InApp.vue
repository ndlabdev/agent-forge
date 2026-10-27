<script setup lang="ts">
import type { NotificationGroup } from '~/types/notification'
import { useMuteKindMutation, useNotificationKindsQuery } from '~/queries/useNotifications'
import { getErrorMessage } from '~/utils/error'

/** What the bell and the Notifications page show, kind by kind
 * (docs/NOTIFICATIONS_PLAN.md N5): one turned off is still made, and still
 * emailed or pushed where that is on, but never listed or counted. */
const toast = useToast()
const kindsQ = useNotificationKindsQuery()
const data = computed(() => kindsQ.data.value?.data)
const muted = computed(() => new Set(data.value?.muted ?? []))
const groups = computed(() => (data.value?.groups ?? []).map(g => ({
  ...g, kinds: (data.value?.kinds ?? []).filter(k => k.group === g.id)
})))
const offIn = (id: NotificationGroup) => groups.value.find(g => g.id === id)?.kinds.filter(k => muted.value.has(k.event)).length ?? 0

const mute = useMuteKindMutation()
async function toggle(kind: string, label: string, show: boolean) {
  try {
    await mute.mutateAsync({ kind, muted: !show })
    toast.add({ title: show ? `“${label}” shown again` : `“${label}” turned off in the app`, color: 'success' })
  } catch (err: unknown) {
    toast.add({ title: 'Couldn\'t change it', description: getErrorMessage(err, ''), color: 'error' })
  }
}
</script>

<template>
  <section
    aria-labelledby="in-app"
    class="space-y-3"
    data-testid="notifications-in-app"
  >
    <div class="px-1">
      <h2
        id="in-app"
        class="text-sm font-semibold"
      >
        Shown in the app
      </h2>
      <p class="text-xs text-toned mt-0.5">
        What the bell and the Notifications page show. A kind turned off is still emailed or pushed where those are on.
      </p>
    </div>
    <USkeleton
      v-if="kindsQ.isLoading.value"
      class="h-40 rounded-xl"
    />
    <div
      v-else
      class="rounded-xl border border-default divide-y divide-default"
    >
      <details
        v-for="g in groups"
        :key="g.id"
        class="group"
        :open="offIn(g.id) > 0"
      >
        <summary class="flex cursor-pointer items-center justify-between gap-3 px-4 py-3 text-sm">
          <span class="font-medium">{{ g.label }}</span>
          <span class="text-xs text-toned">{{ offIn(g.id) ? `${offIn(g.id)} of ${g.kinds.length} off` : `all ${g.kinds.length} shown` }}</span>
        </summary>
        <ul class="px-4 pb-3 grid gap-2 sm:grid-cols-2">
          <li
            v-for="k in g.kinds"
            :key="k.event"
            class="flex items-center justify-between gap-3 text-sm"
          >
            <span class="flex items-center gap-2 min-w-0">
              <UIcon
                :name="k.icon"
                class="size-4 text-toned shrink-0"
              />
              <span class="truncate">{{ k.label }}</span>
            </span>
            <USwitch
              :model-value="!muted.has(k.event)"
              :aria-label="`Show “${k.label}”`"
              :disabled="mute.isPending.value"
              @update:model-value="(v: boolean) => toggle(k.event, k.label, v)"
            />
          </li>
        </ul>
      </details>
    </div>
  </section>
</template>
