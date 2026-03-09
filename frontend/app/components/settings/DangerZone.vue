<script setup lang="ts">
const emit = defineEmits<{
  'delete-account': []
}>()
</script>

<template>
  <div class="space-y-2">
    <h2 class="text-xs font-semibold uppercase tracking-wider text-red-500 dark:text-red-400 px-1">
      Danger Zone
    </h2>
    <div class="rounded-xl border border-red-200 dark:border-red-900/50 bg-default overflow-hidden">
      <div class="flex items-center justify-between px-4 py-3.5">
        <div class="flex items-center gap-3.5">
          <div class="flex items-center justify-center size-9 rounded-lg bg-red-100 dark:bg-red-950/40 shrink-0">
            <UIcon
              name="i-lucide-trash-2"
              class="size-[18px] text-red-500 dark:text-red-400"
            />
          </div>
          <div>
            <p class="text-sm font-medium">
              Delete account
            </p>
            <p class="text-xs text-muted mt-0.5 hidden sm:block">
              Permanently remove your account and all associated data
            </p>
          </div>
        </div>
        <UButton
          label="Delete"
          color="error"
          variant="soft"
          size="xs"
          @click="emit('delete-account')"
        />
      </div>
    </div>
  </div>
</template>
