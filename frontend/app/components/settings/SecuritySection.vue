<script setup lang="ts">
defineProps<{
  hasPassword: boolean
  totpEnabled: boolean
  lastLogin: string
}>()

const emit = defineEmits<{
  changePassword: []
  revokeSessions: []
  setup2FA: []
  disable2FA: []
}>()
</script>

<template>
  <div class="space-y-2">
    <h2 class="text-xs font-semibold uppercase tracking-wider text-muted px-1">
      Security
    </h2>
    <div class="rounded-xl border border-default bg-default divide-y divide-default overflow-hidden">
      <!-- Change password (only for email accounts) -->
      <UButton
        v-if="hasPassword"
        variant="ghost"
        color="neutral"
        class="group w-full justify-start gap-3.5 px-4 py-3.5 h-auto"
        @click="emit('changePassword')"
      >
        <div class="flex items-center justify-center size-9 rounded-lg bg-muted/60 group-hover:bg-primary-50 dark:group-hover:bg-primary-950/40 transition-colors shrink-0">
          <UIcon
            name="i-lucide-lock"
            class="size-4.5 text-muted group-hover:text-primary transition-colors"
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
      </UButton>

      <!-- Two-factor authentication -->
      <div
        v-if="hasPassword"
        class="flex items-center justify-between px-4 py-3.5"
      >
        <div class="flex items-center gap-3.5">
          <div
            class="flex items-center justify-center size-9 rounded-lg shrink-0"
            :class="totpEnabled ? 'bg-emerald-100 dark:bg-emerald-900/30' : 'bg-muted/60'"
          >
            <UIcon
              :name="totpEnabled ? 'i-lucide-shield-check' : 'i-lucide-shield'"
              class="size-4.5"
              :class="totpEnabled ? 'text-emerald-600 dark:text-emerald-400' : 'text-muted'"
            />
          </div>
          <div>
            <div class="flex items-center gap-2">
              <p class="text-sm font-medium">
                Two-factor authentication
              </p>
              <UBadge
                :color="totpEnabled ? 'success' : 'neutral'"
                :variant="totpEnabled ? 'subtle' : 'outline'"
                size="xs"
              >
                {{ totpEnabled ? 'Enabled' : 'Disabled' }}
              </UBadge>
            </div>
            <p class="text-xs text-muted mt-0.5 hidden sm:block">
              {{ totpEnabled ? 'Your account is protected with TOTP' : 'Add an extra layer of security' }}
            </p>
          </div>
        </div>
        <UButton
          :label="totpEnabled ? 'Disable' : 'Enable'"
          :color="totpEnabled ? 'error' : 'primary'"
          :variant="totpEnabled ? 'outline' : 'solid'"
          size="xs"
          @click="totpEnabled ? emit('disable2FA') : emit('setup2FA')"
        />
      </div>

      <!-- Last login -->
      <div class="flex items-center justify-between px-4 py-3.5">
        <div class="flex items-center gap-3.5">
          <div class="flex items-center justify-center size-9 rounded-lg bg-muted/60 shrink-0">
            <UIcon
              name="i-lucide-monitor-smartphone"
              class="size-4.5 text-muted"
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
              class="size-4.5 text-muted"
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
          @click="emit('revokeSessions')"
        />
      </div>
    </div>
  </div>
</template>
