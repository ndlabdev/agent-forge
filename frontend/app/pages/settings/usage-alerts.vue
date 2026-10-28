<script setup lang="ts">
</script>

<template>
  <div>
    <SettingsPageHeader
      title="Usage alerts"
      description="Be told when your credits run low, and cap what a month may spend."
      scope="Your own credits, not an organization's"
    >
      <template #below>
        <p class="text-sm text-toned">
          Also on the <NuxtLink
            to="/alerts#credits"
            class="underline underline-offset-2"
          >Alerts page</NuxtLink>, with the rules on your agents.
        </p>
      </template>
    </SettingsPageHeader>
    <div class="max-w-2xl">
      <AlertCreditAlerts />
    </div>
  </div>
</template>
