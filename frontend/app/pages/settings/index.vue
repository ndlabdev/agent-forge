<script setup lang="ts">
import { useSettingsSummaryQuery } from '~/queries/useSettings'

// On a phone, /settings is the menu; from lg up the menu is beside the page,
// so this opens Profile (docs/SETTINGS_PLAN.md Q6).
const summaryQ = useSettingsSummaryQuery()
const wide = useMediaQuery('(min-width: 1024px)')
watchEffect(() => {
  if (wide.value) navigateTo('/settings/profile', { replace: true })
})
</script>

<template>
  <SettingsNav
    v-if="!wide"
    :summary="summaryQ.data.value?.data"
    list
  />
</template>
