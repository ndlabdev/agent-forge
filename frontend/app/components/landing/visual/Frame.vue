<script setup lang="ts">
// The window the deep-dive pictures sit in (the app's look, as in the hero).
defineProps<{ label: string }>()
</script>

<template>
  <div
    class="overflow-hidden rounded-2xl border border-default bg-default shadow-xl shadow-primary/5"
    role="img"
    :aria-label="label"
  >
    <div
      class="flex items-center gap-2 border-b border-default px-4 py-2.5"
      aria-hidden="true"
    >
      <span class="size-2.5 rounded-full bg-red-400/80" />
      <span class="size-2.5 rounded-full bg-amber-400/80" />
      <span class="size-2.5 rounded-full bg-emerald-400/80" />
    </div>
    <div
      class="space-y-3 p-5 text-sm"
      aria-hidden="true"
    >
      <slot />
    </div>
  </div>
</template>
