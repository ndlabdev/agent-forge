<script setup lang="ts">
import type { Part } from '~/utils/activity'

/** A line in words, its things named in bold and linked (utils/activity). */
defineProps<{ parts: Part[] }>()
</script>

<template>
  <span>
    <template
      v-for="(p, i) in parts"
      :key="i"
    >
      <NuxtLink
        v-if="p.to"
        :to="p.to"
        class="font-semibold text-highlighted underline decoration-default decoration-1 underline-offset-4 hover:decoration-current wrap-break-word"
        :class="p.tone === 'error' ? 'text-error' : ''"
      >{{ p.text }}</NuxtLink>
      <span
        v-else
        :class="[
          p.tone === 'error' ? 'text-error font-semibold' : p.tone === 'warning' ? 'font-semibold' : '',
          p.strong && !p.tone ? 'font-semibold text-highlighted' : ''
        ]"
      >{{ p.text }}</span>
    </template>
  </span>
</template>
