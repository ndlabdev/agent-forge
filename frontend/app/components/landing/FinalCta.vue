<script setup lang="ts">
// S13: the last ask, before the footer (docs/LANDING_PLAN.md §3).
</script>

<template>
  <section
    aria-labelledby="final-cta-title"
    class="px-4 py-20 sm:px-6"
  >
    <div class="relative mx-auto max-w-5xl overflow-hidden rounded-3xl bg-linear-to-br from-blue-600 via-indigo-600 to-violet-700 px-6 py-14 text-center text-white sm:px-12 sm:py-20">
      <div
        aria-hidden="true"
        class="pointer-events-none absolute inset-0 bg-[radial-gradient(50%_80%_at_85%_0%,rgba(255,255,255,0.12),transparent),radial-gradient(45%_70%_at_0%_100%,rgba(76,29,149,0.45),transparent)]"
      />
      <h2
        id="final-cta-title"
        class="relative text-3xl font-bold tracking-tight text-balance sm:text-4xl"
      >
        Put an agent to work today — and stay in control of it
      </h2>
      <p class="relative mx-auto mt-4 max-w-xl text-white text-pretty">
        Start with 150 free credits. No credit card. Bring your own API keys if you prefer.
      </p>
      <div class="relative mt-8 flex flex-col items-stretch gap-3 sm:flex-row sm:justify-center">
        <UButton
          to="/register"
          size="xl"
          color="neutral"
          variant="solid"
          label="Start free"
          trailing-icon="i-lucide-arrow-right"
          class="justify-center bg-white text-blue-700 hover:bg-white/90"
        />
        <UButton
          to="/pricing"
          size="xl"
          variant="outline"
          label="See pricing"
          class="justify-center text-white ring-white/50 hover:bg-white/10"
        />
      </div>
    </div>
  </section>
</template>
