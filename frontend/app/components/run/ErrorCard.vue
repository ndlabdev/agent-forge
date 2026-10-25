<script setup lang="ts">
const props = defineProps<{
  errorMessage: string
  /** What to do about it (utils/runs.errorNext). */
  next?: { hint: string, action?: { label: string, to: string } } | null
}>()

const errorCategory = computed(() => classifyError(props.errorMessage))
</script>

<template>
  <div class="rounded-xl border border-red-200 dark:border-red-900/50 bg-red-50 dark:bg-red-950/30 overflow-hidden">
    <div class="flex items-center gap-2 px-5 py-3 border-b border-red-100 dark:border-red-900/50">
      <UIcon
        :name="ERROR_CATEGORIES[errorCategory ?? 'other']?.icon ?? 'i-lucide-x-circle'"
        class="w-4 h-4 text-red-600 dark:text-red-400"
      />
      <h3 class="text-sm font-semibold text-red-700 dark:text-red-400">
        Error
      </h3>
      <UBadge
        v-if="errorCategory && errorCategory !== 'other'"
        size="sm"
        color="error"
        variant="subtle"
      >
        {{ ERROR_CATEGORIES[errorCategory]?.label ?? errorCategory }}
      </UBadge>
    </div>
    <div class="p-5">
      <p class="text-sm text-red-700 dark:text-red-300 wrap-break-word">
        {{ errorMessage }}
      </p>
      <div
        v-if="next"
        class="mt-3 flex flex-wrap items-center gap-3 text-sm"
        data-testid="run-error-next"
      >
        <span class="text-default">{{ next.hint }}</span>
        <UButton
          v-if="next.action"
          :to="next.action.to"
          size="xs"
          color="neutral"
          variant="outline"
          trailing-icon="i-lucide-arrow-right"
          :label="next.action.label"
        />
      </div>
    </div>
  </div>
</template>
