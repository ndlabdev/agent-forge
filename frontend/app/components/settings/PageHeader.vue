<script setup lang="ts">
/** The top of a Settings page: what it is, who it applies to, its main action. */
defineProps<{
  title: string
  description?: string
  /** Who it applies to: "Only you", "Demo Team"… */
  scope?: string
}>()
</script>

<template>
  <div class="flex flex-col sm:flex-row sm:items-start gap-3 mb-6">
    <div class="flex-1 min-w-0 max-w-2xl space-y-1">
      <h2 class="text-xl font-semibold text-highlighted">
        {{ title }}
      </h2>
      <p
        v-if="description"
        class="text-sm text-toned"
      >
        {{ description }}
      </p>
      <p
        v-if="scope"
        class="flex items-center gap-1.5 text-xs text-toned"
        data-testid="settings-scope"
      >
        <UIcon
          name="i-lucide-users"
          class="size-3.5"
        />
        {{ scope }}
      </p>
      <slot name="below" />
    </div>
    <div
      v-if="$slots.default"
      class="flex flex-wrap items-center gap-2 sm:ms-auto shrink-0"
    >
      <slot />
    </div>
  </div>
</template>
