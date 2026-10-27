<script setup lang="ts">
import type { UserOut } from '~/types/user'

defineProps<{
  user: UserOut
  isPending: boolean
}>()

defineEmits<{
  toggle: [value: boolean]
}>()
</script>

<template>
  <section class="space-y-3">
    <div class="px-1">
      <h2 class="text-sm font-semibold">
        Email Notifications
      </h2>
      <p class="text-xs text-muted mt-0.5">
        Control whether you receive email notifications globally
      </p>
    </div>

    <div class="rounded-xl border border-default bg-default divide-y divide-default overflow-hidden">
      <div class="flex items-center justify-between gap-4 px-5 py-4">
        <div class="flex items-center gap-3.5">
          <div class="flex items-center justify-center size-10 rounded-xl bg-primary-100 dark:bg-primary-900/30 shrink-0">
            <UIcon
              name="i-lucide-mail"
              class="size-5 text-primary"
            />
          </div>
          <div>
            <p class="text-sm font-medium">
              Email notifications
            </p>
            <p class="text-xs text-muted mt-0.5">
              Receive email alerts when agent runs complete, fail, or time out
            </p>
          </div>
        </div>
        <USwitch
          :model-value="user.email_notifications"
          :loading="isPending"
          aria-label="Email notifications"
          @update:model-value="$emit('toggle', $event)"
        />
      </div>

      <div
        v-if="!user.email_notifications"
        class="flex items-center gap-2.5 px-5 py-3 bg-amber-50/50 dark:bg-amber-950/20"
      >
        <UIcon
          name="i-lucide-info"
          class="size-4 text-amber-500 shrink-0"
        />
        <p class="text-xs text-muted">
          Email notifications are disabled globally. Per-agent email settings will be ignored until you enable this.
        </p>
      </div>
    </div>
  </section>
</template>
