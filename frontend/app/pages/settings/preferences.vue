<script setup lang="ts">
import { useUpdateProfileMutation, useUserQuery } from '~/queries/useUser'
import { viewerTimeZone } from '~/queries/useActivity'
import { getErrorMessage } from '~/utils/error'

// docs/SETTINGS_PLAN.md S4: your time zone (emails go out at 9:00 in it) and
// how the app looks on this device.
const toast = useToast()
const { data: userData, isLoading } = useUserQuery()
const user = computed(() => userData.value?.data)
const update = useUpdateProfileMutation()

// One name per zone, as this browser says it ("Asia/Ho_Chi_Minh" may be "Asia/Saigon").
function canon(zone: string): string {
  try {
    return new Intl.DateTimeFormat('en-US', { timeZone: zone }).resolvedOptions().timeZone
  } catch {
    return zone
  }
}
const browserZone = canon(viewerTimeZone())
const zones = (() => {
  try {
    return Intl.supportedValuesOf('timeZone')
  } catch {
    return [browserZone]
  }
})()
function offset(zone: string): string {
  try {
    const part = new Intl.DateTimeFormat('en-US', { timeZone: zone, timeZoneName: 'shortOffset' })
      .formatToParts(new Date()).find(p => p.type === 'timeZoneName')
    return part?.value ?? ''
  } catch {
    return ''
  }
}
const items = zones.map(z => ({ label: `${z.replaceAll('_', ' ')} (${offset(z)})`, value: z }))
const zone = computed(() => canon(user.value?.timezone ?? 'UTC'))

async function setZone(value: string) {
  if (!value || value === zone.value) return
  try {
    await update.mutateAsync({ timezone: value })
    toast.add({ title: `Time zone: ${value.replaceAll('_', ' ')}`, color: 'success' })
  } catch (err: unknown) {
    toast.add({ title: 'Couldn\'t change the time zone', description: getErrorMessage(err, ''), color: 'error' })
  }
}
const colorMode = useColorMode()
const THEMES = [
  { label: 'System', value: 'system', icon: 'i-lucide-monitor' },
  { label: 'Light', value: 'light', icon: 'i-lucide-sun' },
  { label: 'Dark', value: 'dark', icon: 'i-lucide-moon' }
]
</script>

<template>
  <div class="space-y-8 max-w-2xl">
    <SettingsPageHeader
      title="Preferences"
      description="Your time zone, and how the app looks on this device."
    />

    <USkeleton
      v-if="isLoading"
      class="h-40 rounded-xl"
    />

    <section
      v-else-if="user"
      aria-labelledby="pref-tz"
      class="rounded-xl border border-default p-5 space-y-3"
    >
      <h3
        id="pref-tz"
        class="text-base font-semibold text-highlighted"
      >
        Time zone
      </h3>
      <p class="text-sm text-toned">
        Daily and weekly digests go out at 9:00 and reports at 9:05 in this time zone.
        Times in the app follow this browser ({{ browserZone.replaceAll('_', ' ') }}).
      </p>
      <USelectMenu
        :model-value="zone"
        :items="items"
        value-key="value"
        :search-input="{ placeholder: 'Search a city or region' }"
        aria-label="Time zone"
        class="w-full sm:w-96"
        :loading="update.isPending.value"
        data-testid="timezone-select"
        @update:model-value="setZone($event as string)"
      />
      <div
        v-if="zone !== browserZone"
        class="flex flex-wrap items-center gap-2 text-sm"
      >
        <span class="text-toned">This browser is in {{ browserZone.replaceAll('_', ' ') }}.</span>
        <UButton
          size="xs"
          color="neutral"
          variant="outline"
          :label="`Use ${browserZone.replaceAll('_', ' ')}`"
          @click="setZone(browserZone)"
        />
      </div>
      <p
        v-if="!user.timezone"
        class="text-xs text-toned"
      >
        Not set yet: emails go out at 9:00 UTC.
      </p>
    </section>

    <section
      aria-labelledby="pref-theme"
      class="rounded-xl border border-default p-5 space-y-3"
    >
      <h3
        id="pref-theme"
        class="text-base font-semibold text-highlighted"
      >
        Appearance
      </h3>
      <p class="text-sm text-toned">
        On this device only.
      </p>
      <div
        role="radiogroup"
        aria-label="Appearance"
        class="flex flex-wrap gap-2"
      >
        <UButton
          v-for="t in THEMES"
          :key="t.value"
          role="radio"
          :aria-checked="colorMode.preference === t.value"
          :icon="t.icon"
          :label="t.label"
          color="neutral"
          :variant="colorMode.preference === t.value ? 'solid' : 'outline'"
          @click="colorMode.preference = t.value"
        />
      </div>
    </section>
  </div>
</template>
