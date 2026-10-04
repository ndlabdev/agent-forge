<script setup lang="ts">
import { useUserTier } from '~/composables/useUserTier'
import type { ResearchDepth } from '~/types/run'

const enabled = defineModel<boolean>('enabled', { default: false })
const depth = defineModel<ResearchDepth>('depth', { default: 'quick' })

const { tier: userTier } = useUserTier()
const depthOptions = computed(() => RESEARCH_DEPTHS.map(d => ({
  ...d,
  locked: (TIER_ORDER[userTier.value] ?? 0) < (TIER_ORDER[d.minTier] ?? 0)
})))
</script>

<template>
  <div
    class="rounded-lg border transition-colors"
    :class="enabled ? 'border-teal-300 dark:border-teal-800 bg-teal-50/50 dark:bg-teal-950/20' : 'border-default'"
  >
    <label class="flex items-center gap-3 px-3 py-2.5 cursor-pointer">
      <USwitch
        v-model="enabled"
        size="sm"
      />
      <UIcon
        name="i-lucide-telescope"
        class="size-4 text-teal-600 dark:text-teal-400 shrink-0"
      />
      <span class="text-sm font-medium shrink-0">Deep research</span>
      <span class="text-xs text-muted hidden sm:inline truncate">
        Searches the web and the agent's knowledge bases, then writes a cited report
      </span>
    </label>

    <div
      v-if="enabled"
      class="grid sm:grid-cols-3 gap-2 px-3 pb-3"
      role="radiogroup"
      aria-label="Research depth"
    >
      <button
        v-for="d in depthOptions"
        :key="d.value"
        type="button"
        role="radio"
        :aria-checked="depth === d.value"
        :disabled="d.locked"
        class="rounded-lg border px-3 py-2 text-left transition-colors disabled:opacity-50 disabled:cursor-not-allowed"
        :class="depth === d.value
          ? 'border-teal-500 bg-white dark:bg-gray-900 ring-1 ring-teal-500'
          : 'border-default bg-white/60 dark:bg-gray-900/60 hover:border-teal-300'"
        @click="depth = d.value"
      >
        <div class="flex items-center gap-1.5">
          <span class="text-sm font-medium">{{ d.label }}</span>
          <UBadge
            v-if="d.locked"
            size="xs"
            variant="subtle"
            color="neutral"
          >
            {{ d.minTier === 'pro' ? 'Pro' : 'Business' }}
          </UBadge>
          <span class="ml-auto text-[11px] text-muted tabular-nums">×{{ d.creditMultiplier }} credits</span>
        </div>
        <p class="text-[11px] text-muted mt-0.5 leading-snug">
          {{ d.description }}
        </p>
      </button>
    </div>
  </div>
</template>
