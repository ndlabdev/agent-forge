<script setup lang="ts">
import { useUserQuery } from '~/queries/useUser'
import { useAuditLogsQuery } from '~/queries/useAuditLogs'
import { useSessionsQuery, useSettingsSummaryQuery, useSignOutOthersMutation, useSignOutSessionsMutation } from '~/queries/useSettings'
import { formatTimeAgo, formatDateTimeShort } from '~/utils/formatters'
import { getErrorMessage } from '~/utils/error'

// docs/SETTINGS_PLAN.md: how you sign in, where you're signed in, what
// happened to your account lately, and deleting it.
const toast = useToast()
const { data: userData } = useUserQuery()
const user = computed(() => userData.value?.data)
const summaryQ = useSettingsSummaryQuery()
const summary = computed(() => summaryQ.data.value?.data)
// Two-factor turned on or off in its dialog: the banner and the menu follow.
watch(() => user.value?.totp_enabled, (now, before) => {
  if (before !== undefined && now !== before) summaryQ.refetch()
})

const sessionsQ = useSessionsQuery()
const sessions = computed(() => sessionsQ.data.value?.data ?? [])
const others = computed(() => sessions.value.filter(s => !s.current).length)

// One line a device: a browser that signed in several times has several
// sessions (each lives a week); they go together. Sessions from before
// devices were recorded are one line of their own.
interface Device {
  key: string
  device: string | null
  ip: string | null
  current: boolean
  ids: string[]
  lastActive: string | null
  firstSignIn: string | null
}
const devices = computed<Device[]>(() => {
  const byKey = new Map<string, Device>()
  for (const s of sessions.value) {
    const key = s.device ? `${s.device}|${s.ip ?? ''}` : 'earlier'
    const d = byKey.get(key) ?? { key, device: s.device, ip: s.ip, current: false, ids: [], lastActive: null, firstSignIn: null }
    d.current ||= s.current
    if (!s.current) d.ids.push(s.id)
    if (s.last_active_at && (!d.lastActive || s.last_active_at > d.lastActive)) d.lastActive = s.last_active_at
    if (s.signed_in_at && (!d.firstSignIn || s.signed_in_at < d.firstSignIn)) d.firstSignIn = s.signed_in_at
    byKey.set(key, d)
  }
  return [...byKey.values()].sort((a, b) => Number(b.current) - Number(a.current)
    || Number(a.key === 'earlier') - Number(b.key === 'earlier')
    || (b.lastActive ?? '').localeCompare(a.lastActive ?? ''))
})
const SHOWN = 6
const allDevices = ref(false)
const shownDevices = computed(() => allDevices.value ? devices.value : devices.value.slice(0, SHOWN))

const signOut = useSignOutSessionsMutation()
const signOutOthers = useSignOutOthersMutation()
const leaving = ref<string | null>(null)

function nameOf(d: Device) {
  return d.device ?? 'Sign-ins from before devices were recorded'
}
async function onSignOut(d: Device) {
  leaving.value = d.key
  try {
    const r = await signOut.mutateAsync(d.ids)
    const n = r.data?.signed_out ?? d.ids.length
    toast.add({ title: `${d.device ?? 'Those sign-ins'}: signed out${n > 1 ? ` (${n} sessions)` : ''}`, color: 'success' })
  } catch (err: unknown) {
    toast.add({ title: 'Couldn\'t sign it out', description: getErrorMessage(err, ''), color: 'error' })
  } finally {
    leaving.value = null
  }
}
const confirmOthers = ref(false)
async function onSignOutOthers() {
  try {
    await signOutOthers.mutateAsync()
    confirmOthers.value = false
    toast.add({ title: 'Signed out everywhere else', color: 'success' })
  } catch (err: unknown) {
    toast.add({ title: 'Couldn\'t sign them out', description: getErrorMessage(err, ''), color: 'error' })
  }
}

const eventsQ = useAuditLogsQuery(['security', 'signin'], 6)
const events = computed(() => eventsQ.data.value?.pages[0]?.data ?? [])

const showPassword = ref(false)
const show2FASetup = ref(false)
const show2FADisable = ref(false)
const showDelete = ref(false)

const lookAt = computed(() => {
  const s = summary.value
  if (!s) return []
  const out: string[] = []
  if (s.has_password && !s.two_factor) out.push('Two-factor authentication is off.')
  if (s.failed_sign_ins_30d) out.push(`${s.failed_sign_ins_30d} failed sign-in${s.failed_sign_ins_30d === 1 ? '' : 's'} in the last 30 days.`)
  return out
})
</script>

<template>
  <div class="space-y-8 max-w-3xl">
    <SettingsPageHeader
      title="Security"
      description="How you sign in, where you're signed in, and what happened to your account."
    />

    <UAlert
      v-if="lookAt.length"
      color="warning"
      variant="subtle"
      icon="i-lucide-shield-alert"
      :ui="{ title: 'text-highlighted font-semibold', description: 'text-default opacity-100' }"
      :title="lookAt.length === 1 ? '1 thing to look at' : `${lookAt.length} things to look at`"
      :description="lookAt.join(' ')"
      data-testid="security-look-at"
    />

    <!-- Sign-in -->
    <section
      aria-labelledby="sec-signin"
      class="space-y-3"
    >
      <h3
        id="sec-signin"
        class="text-base font-semibold text-highlighted"
      >
        Signing in
      </h3>
      <div class="rounded-xl border border-default divide-y divide-default">
        <div
          v-if="user?.has_password"
          class="flex flex-wrap items-center gap-3 px-4 py-3.5"
        >
          <div class="flex-1 min-w-48">
            <p class="text-sm font-medium text-highlighted">
              Password
            </p>
            <p class="text-xs text-toned">
              Changing it signs out your other devices.
            </p>
          </div>
          <UButton
            color="neutral"
            variant="outline"
            size="sm"
            label="Change password"
            @click="showPassword = true"
          />
        </div>
        <div
          v-if="user?.has_password"
          class="flex flex-wrap items-center gap-3 px-4 py-3.5"
          data-testid="two-factor-row"
        >
          <div class="flex-1 min-w-48">
            <p class="flex items-center gap-2 text-sm font-medium text-highlighted">
              Two-factor authentication
              <SettingsPill :tone="user.totp_enabled ? 'success' : 'warning'">
                {{ user.totp_enabled ? 'On' : 'Off' }}
              </SettingsPill>
            </p>
            <p class="text-xs text-toned">
              {{ user.totp_enabled
                ? 'A code from your authenticator app at each sign-in.'
                : 'Ask for a code from an authenticator app at each sign-in. Your account can approve tools and spend credits.' }}
            </p>
          </div>
          <UButton
            v-if="user.totp_enabled"
            color="neutral"
            variant="outline"
            size="sm"
            label="Turn off"
            @click="show2FADisable = true"
          />
          <UButton
            v-else
            size="sm"
            label="Turn on"
            @click="show2FASetup = true"
          />
        </div>
        <div
          v-if="user && !user.has_password"
          class="px-4 py-3.5"
        >
          <p class="text-sm font-medium text-highlighted">
            You sign in with {{ (user.oauth_providers ?? []).map(p => p === 'github' ? 'GitHub' : p === 'google' ? 'Google' : p).join(' or ') || 'another account' }}
          </p>
          <p class="text-xs text-toned">
            Its own security settings (and two-factor) protect your Heedpilot account.
          </p>
        </div>
      </div>
    </section>

    <!-- Sessions -->
    <section
      aria-labelledby="sec-sessions"
      class="space-y-3"
    >
      <div class="flex flex-wrap items-center justify-between gap-2">
        <h3
          id="sec-sessions"
          class="text-base font-semibold text-highlighted"
        >
          Where you're signed in
        </h3>
        <UButton
          v-if="others"
          color="neutral"
          variant="outline"
          size="sm"
          :label="others === 1 ? 'Sign out of the other session' : `Sign out of all ${others} other sessions`"
          @click="confirmOthers = true"
        />
      </div>
      <USkeleton
        v-if="sessionsQ.isLoading.value"
        class="h-24 rounded-xl"
      />
      <ul
        v-else
        class="rounded-xl border border-default divide-y divide-default"
        data-testid="sessions"
      >
        <li
          v-for="d in shownDevices"
          :key="d.key"
          class="flex flex-wrap items-center gap-3 px-4 py-3"
        >
          <UIcon
            :name="/iPhone|Android|iPad/.test(d.device ?? '') ? 'i-lucide-smartphone' : d.device && !/ on /.test(d.device) ? 'i-lucide-terminal' : d.device ? 'i-lucide-monitor' : 'i-lucide-history'"
            class="size-5 shrink-0 text-toned"
          />
          <div class="flex-1 min-w-48">
            <p class="flex flex-wrap items-center gap-2 text-sm font-medium text-highlighted">
              {{ nameOf(d) }}
              <SettingsPill
                v-if="d.current"
                tone="success"
              >
                This device
              </SettingsPill>
              <span
                v-if="d.ids.length + (d.current ? 1 : 0) > 1"
                class="text-xs font-normal text-toned"
              >{{ d.ids.length + (d.current ? 1 : 0) }} sessions</span>
            </p>
            <p class="text-xs text-toned">
              <span v-if="d.ip">{{ d.ip }} · </span>
              <span>{{ d.current ? 'active now' : d.lastActive ? `active ${formatTimeAgo(d.lastActive).toLowerCase()}` : 'active recently' }}</span>
              <span v-if="d.firstSignIn"> · signed in {{ formatDateTimeShort(d.firstSignIn) }}</span>
            </p>
          </div>
          <UButton
            v-if="d.ids.length"
            color="neutral"
            variant="outline"
            size="sm"
            :label="d.current ? 'Sign out the others' : 'Sign out'"
            :aria-label="d.current ? `Sign out the other sessions of ${nameOf(d)}` : `Sign out ${nameOf(d)}`"
            :loading="leaving === d.key"
            @click="onSignOut(d)"
          />
        </li>
        <li
          v-if="!devices.length"
          class="px-4 py-3 text-sm text-toned"
        >
          Couldn't list your sessions.
        </li>
      </ul>
      <UButton
        v-if="devices.length > SHOWN"
        color="neutral"
        variant="link"
        size="sm"
        class="px-0"
        :label="allDevices ? 'Show fewer' : `Show ${devices.length - SHOWN} more`"
        @click="allDevices = !allDevices"
      />
    </section>

    <!-- Recent events -->
    <section
      aria-labelledby="sec-events"
      class="space-y-3"
    >
      <div class="flex flex-wrap items-center justify-between gap-2">
        <h3
          id="sec-events"
          class="text-base font-semibold text-highlighted"
        >
          Recent sign-ins and security events
        </h3>
        <UButton
          to="/settings/audit-log"
          variant="link"
          size="sm"
          trailing-icon="i-lucide-arrow-right"
          label="Full audit log"
          class="px-0"
        />
      </div>
      <USkeleton
        v-if="eventsQ.isLoading.value"
        class="h-32 rounded-xl"
      />
      <ul
        v-else-if="events.length"
        class="rounded-xl border border-default divide-y divide-default"
        data-testid="security-events"
      >
        <SettingsAuditRow
          v-for="e in events"
          :key="e.id"
          :item="e"
        />
      </ul>
      <p
        v-else
        class="text-sm text-toned"
      >
        Nothing yet.
      </p>
      <p
        v-if="summary && !summary.failed_sign_ins_30d"
        class="text-xs text-toned"
      >
        No failed sign-ins in the last 30 days.
      </p>
    </section>

    <!-- Delete -->
    <section
      aria-labelledby="sec-delete"
      class="rounded-xl border border-error/40 px-4 py-3.5 flex flex-wrap items-center gap-3"
    >
      <div class="flex-1 min-w-48">
        <h3
          id="sec-delete"
          class="text-sm font-medium text-highlighted"
        >
          Delete account
        </h3>
        <p class="text-xs text-toned">
          Removes your agents, runs, keys and secrets for good.
          <template v-if="summary?.org?.role === 'owner'">
            You own {{ summary.org.name }}: hand it over or delete it first.
          </template>
        </p>
      </div>
      <UButton
        color="error"
        variant="outline"
        size="sm"
        label="Delete account…"
        @click="showDelete = true"
      />
    </section>

    <UModal
      v-model:open="confirmOthers"
      :title="others === 1 ? 'Sign out of the other session?' : `Sign out of ${others} other sessions?`"
      description="Every other browser and device will need to sign in again. This one stays signed in."
      :ui="{ footer: 'justify-end' }"
    >
      <template #footer>
        <UButton
          color="neutral"
          variant="outline"
          label="Cancel"
          @click="confirmOthers = false"
        />
        <UButton
          label="Sign them out"
          :loading="signOutOthers.isPending.value"
          @click="onSignOutOthers"
        />
      </template>
    </UModal>

    <LazySettingsChangePasswordModal v-model:open="showPassword" />
    <LazySettingsTwoFactorSetupModal v-model:open="show2FASetup" />
    <LazySettingsTwoFactorDisableModal v-model:open="show2FADisable" />
    <LazySettingsDeleteAccountModal
      v-model:open="showDelete"
      :has-password="user?.has_password ?? false"
    />
  </div>
</template>
