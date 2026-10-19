<script setup lang="ts">
import { BRAND } from '~/utils/brand'

defineProps<{
  size?: 'sm' | 'md' | 'lg'
  variant?: 'default' | 'white'
  hideText?: boolean
}>()

const sizeClasses = {
  sm: { icon: 'size-8', iconInner: 'size-4.5', text: 'text-base' },
  md: { icon: 'size-10', iconInner: 'size-6', text: 'text-xl' },
  lg: { icon: 'size-12', iconInner: 'size-7', text: 'text-xl' }
}
</script>

<template>
  <div class="flex items-center gap-2.5">
    <div
      class="flex items-center justify-center shrink-0"
      :class="[
        sizeClasses[size ?? 'sm'].icon,
        variant === 'white'
          ? 'rounded-xl bg-white/20 backdrop-blur-sm text-white'
          : 'rounded-lg bg-primary text-white'
      ]"
    >
      <UIcon
        name="i-lucide-bot"
        :class="sizeClasses[size ?? 'sm'].iconInner"
      />
    </div>
    <span
      v-if="!hideText"
      class="font-bold tracking-tight"
      :class="[
        sizeClasses[size ?? 'sm'].text,
        variant === 'white' ? 'text-white' : 'text-highlighted'
      ]"
    >
      {{ BRAND }}
    </span>
  </div>
</template>
