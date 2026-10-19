<script setup lang="ts">
// The analytics cookie banner (utils/analytics): accept or reject, equally
// easy; nothing loads before "Accept". Rendered only in the browser, and only
// while a GA id is configured and no choice is stored.
const { enabled, bannerOpen, choose } = useConsent()
</script>

<template>
  <Transition
    enter-active-class="transition duration-200 ease-out motion-reduce:transition-none"
    enter-from-class="translate-y-4 opacity-0"
    leave-active-class="transition duration-150 ease-in motion-reduce:transition-none"
    leave-to-class="translate-y-4 opacity-0"
  >
    <section
      v-if="enabled && bannerOpen"
      aria-labelledby="consent-title"
      class="fixed inset-x-3 bottom-3 z-50 mx-auto max-w-xl rounded-2xl border border-default bg-default p-5 shadow-2xl sm:inset-x-6 sm:bottom-6"
    >
      <h2
        id="consent-title"
        class="font-semibold"
      >
        Cookies for analytics?
      </h2>
      <p class="mt-1.5 text-sm text-muted">
        With your OK, Google Analytics measures how our public pages are used, so we can improve them. It never runs inside the app.
        <NuxtLink
          to="/privacy#cookies"
          class="text-primary underline underline-offset-2"
        >Privacy Policy</NuxtLink>
      </p>
      <div class="mt-4 flex flex-col gap-2 sm:flex-row sm:justify-end">
        <UButton
          label="Reject"
          color="neutral"
          variant="outline"
          class="justify-center"
          @click="choose('denied')"
        />
        <UButton
          label="Accept"
          class="justify-center"
          @click="choose('granted')"
        />
      </div>
    </section>
  </Transition>
</template>
