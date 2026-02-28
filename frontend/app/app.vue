<template>
  <UApp :tooltip="{ delayDuration: 0 }">
    <NuxtLayout>
      <NuxtPage :keepalive="{ max: 5 }" />
    </NuxtLayout>
  </UApp>
</template>
