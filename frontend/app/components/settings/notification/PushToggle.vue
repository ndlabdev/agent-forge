<script setup lang="ts">
const toast = useToast()
const { isSupported, permission, isSubscribed, isBusy, subscribe, unsubscribe } = usePushNotifications()

async function onToggle(value: boolean) {
  try {
    if (value) {
      const ok = await subscribe()
      if (!ok) {
        toast.add({
          title: permission.value === 'denied'
            ? 'Browser notifications are blocked'
            : 'Push notifications not enabled',
          description: permission.value === 'denied'
            ? 'Allow notifications for this site in your browser settings, then try again.'
            : undefined,
          color: 'warning'
        })
        return
      }
      toast.add({ title: 'Browser push enabled', color: 'success' })
    } else {
      await unsubscribe()
      toast.add({ title: 'Browser push disabled', color: 'success' })
    }
  } catch (err: unknown) {
    toast.add({ title: 'Failed to update browser push', description: getErrorMessage(err), color: 'error' })
  }
}
</script>

<template>
  <section
    v-if="isSupported"
    class="space-y-3"
  >
    <div class="px-1">
      <h2 class="text-sm font-semibold">
        Browser Push
      </h2>
      <p class="text-xs text-muted mt-0.5">
        Get notified in your browser even when Heedpilot isn't open
      </p>
    </div>

    <div class="rounded-xl border border-default bg-default divide-y divide-default overflow-hidden">
      <div class="flex items-center justify-between gap-4 px-5 py-4">
        <div class="flex items-center gap-3.5">
          <div class="flex items-center justify-center size-10 rounded-xl bg-primary-100 dark:bg-primary-900/30 shrink-0">
            <UIcon
              name="i-lucide-bell-ring"
              class="size-5 text-primary"
            />
          </div>
          <div>
            <p class="text-sm font-medium">
              Browser push notifications
            </p>
            <p class="text-xs text-muted mt-0.5">
              Receive push alerts when agent runs complete, fail, or time out
            </p>
          </div>
        </div>
        <USwitch
          :model-value="isSubscribed"
          :loading="isBusy"
          aria-label="Browser push notifications"
          @update:model-value="onToggle"
        />
      </div>

      <div
        v-if="permission === 'denied'"
        class="flex items-center gap-2.5 px-5 py-3 bg-amber-50/50 dark:bg-amber-950/20"
      >
        <UIcon
          name="i-lucide-info"
          class="size-4 text-amber-500 shrink-0"
        />
        <p class="text-xs text-muted">
          Notifications are blocked for this site. Update your browser's site settings to enable them.
        </p>
      </div>
    </div>
  </section>
</template>
