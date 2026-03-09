<script setup lang="ts">
defineProps<{
  hasPassword: boolean
  lastLogin: string
}>()

const emit = defineEmits<{
  'change-password': []
  'revoke-sessions': []
}>()
</script>

<template>
  <div class="space-y-2">
    <h2 class="text-xs font-semibold uppercase tracking-wider text-muted px-1">
      Security
    </h2>
    <div class="rounded-xl border border-default bg-default divide-y divide-default overflow-hidden">
      <!-- Change password (only for email accounts) -->
      <button
        v-if="hasPassword"
        class="group flex items-center gap-3.5 px-4 py-3.5 w-full text-left transition-colors hover:bg-muted/50"
        @click="emit('change-password')"
      >
        <div class="flex items-center justify-center size-9 rounded-lg bg-muted/60 group-hover:bg-primary-50 dark:group-hover:bg-primary-950/40 transition-colors shrink-0">
          <UIcon
            name="i-lucide-lock"
            class="size-[18px] text-muted group-hover:text-primary transition-colors"
          />
        </div>
        <div class="flex-1 min-w-0 text-left">
          <p class="text-sm font-medium">
            Change password
          </p>
          <p class="text-xs text-muted mt-0.5 hidden sm:block">
            Update your account password
          </p>
        </div>
        <UIcon
          name="i-lucide-chevron-right"
          class="size-4 text-muted shrink-0 transition-transform group-hover:translate-x-0.5"
        />
      </button>

      <!-- Last login -->
      <div class="flex items-center justify-between px-4 py-3.5">
        <div class="flex items-center gap-3.5">
          <div class="flex items-center justify-center size-9 rounded-lg bg-muted/60 shrink-0">
            <UIcon
              name="i-lucide-monitor-smartphone"
              class="size-[18px] text-muted"
            />
          </div>
          <div>
            <p class="text-sm font-medium">
              Last login
            </p>
            <p class="text-xs text-muted mt-0.5">
              {{ lastLogin }}
            </p>
          </div>
        </div>
      </div>

      <!-- Sign out everywhere -->
      <div class="flex items-center justify-between px-4 py-3.5">
        <div class="flex items-center gap-3.5">
          <div class="flex items-center justify-center size-9 rounded-lg bg-muted/60 shrink-0">
            <UIcon
              name="i-lucide-log-out"
              class="size-[18px] text-muted"
            />
          </div>
          <div>
            <p class="text-sm font-medium">
              Sign out everywhere
            </p>
            <p class="text-xs text-muted mt-0.5 hidden sm:block">
              Revoke all active sessions on other devices
            </p>
          </div>
        </div>
        <UButton
          label="Revoke"
          color="neutral"
          variant="outline"
          size="xs"
          @click="emit('revoke-sessions')"
        />
      </div>
    </div>
  </div>
</template>
