<script setup lang="ts">
import type { UserOut } from '~/types/user'

defineProps<{
  user: UserOut
  isSending: boolean
}>()

defineEmits<{
  send: []
}>()
</script>

<template>
  <section class="space-y-3">
    <div class="px-1">
      <h2 class="text-sm font-semibold">
        Test Email
      </h2>
      <p class="text-xs text-muted mt-0.5">
        Verify that email delivery is working for your account
      </p>
    </div>

    <div class="rounded-xl border border-default bg-default overflow-hidden">
      <div class="flex items-center justify-between gap-4 px-5 py-4">
        <div class="flex items-center gap-3.5">
          <div class="flex items-center justify-center size-10 rounded-xl bg-muted/50 shrink-0">
            <UIcon
              name="i-lucide-send"
              class="size-5 text-muted"
            />
          </div>
          <div>
            <p class="text-sm font-medium">
              Send test email
            </p>
            <p class="text-xs text-muted mt-0.5">
              Send a test email to <span class="font-medium">{{ user.email }}</span>
            </p>
          </div>
        </div>
        <UButton
          label="Send"
          icon="i-lucide-send"
          size="sm"
          variant="soft"
          :loading="isSending"
          :disabled="!user.email_notifications"
          @click="$emit('send')"
        />
      </div>
    </div>
  </section>
</template>
