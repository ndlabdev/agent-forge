<script setup lang="ts">
/** A short state ("2FA off", "This device"): a tinted background and a dot
 * carry the tone; the words stay in the main text colour, readable at AA in
 * both themes (tone-coloured words on a tint are not, at this size). */
withDefaults(defineProps<{ tone?: 'warning' | 'success' | 'neutral' }>(), { tone: 'neutral' })
</script>

<template>
  <span
    class="inline-flex shrink-0 items-center gap-1.5 rounded-full px-2 py-px text-xs font-medium text-highlighted"
    :class="{ warning: 'bg-warning/15', success: 'bg-success/15', neutral: 'bg-elevated' }[tone]"
  >
    <span
      class="size-1.5 rounded-full"
      :class="{ warning: 'bg-warning', success: 'bg-success', neutral: 'bg-(--ui-text-toned)' }[tone]"
      aria-hidden="true"
    />
    <slot />
  </span>
</template>
