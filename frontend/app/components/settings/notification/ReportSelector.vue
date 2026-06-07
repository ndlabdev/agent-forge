<script setup lang="ts">
import type { UserOut } from '~/types/user'
import { REPORT_OPTIONS } from '~/utils/constants'

defineProps<{
  user: UserOut
  isPending: boolean
}>()

defineEmits<{
  select: [value: string]
}>()
</script>

<template>
  <section class="space-y-3">
    <div class="px-1">
      <h2 class="text-sm font-semibold">
        Analytics Reports
      </h2>
      <p class="text-xs text-muted mt-0.5">
        Receive a cost &amp; usage report by email, with a breakdown by agent
      </p>
    </div>

    <div class="rounded-xl border border-default bg-default divide-y divide-default overflow-hidden">
      <UButton
        v-for="option in REPORT_OPTIONS"
        :key="option.value"
        variant="ghost"
        color="neutral"
        :disabled="isPending || !user.email_notifications"
        class="flex items-center justify-between gap-4 px-5 py-4 w-full rounded-none"
        :class="{ 'bg-primary-50/50 dark:bg-primary-950/20': user.email_report_frequency === option.value }"
        @click="user.email_report_frequency !== option.value && $emit('select', option.value)"
      >
        <div class="flex items-center gap-3.5">
          <div
            class="flex items-center justify-center size-10 rounded-xl shrink-0"
            :class="user.email_report_frequency === option.value
              ? 'bg-primary-100 dark:bg-primary-900/30'
              : 'bg-muted/50'"
          >
            <UIcon
              :name="option.icon"
              class="size-5"
              :class="user.email_report_frequency === option.value ? 'text-primary' : 'text-muted'"
            />
          </div>
          <div class="text-left">
            <p class="text-sm font-medium">
              {{ option.label }}
            </p>
            <p class="text-xs text-muted mt-0.5">
              {{ option.description }}
            </p>
          </div>
        </div>
        <div
          class="size-5 rounded-full border-2 shrink-0 flex items-center justify-center transition-colors"
          :class="user.email_report_frequency === option.value
            ? 'border-primary bg-primary'
            : 'border-muted'"
        >
          <div
            v-if="user.email_report_frequency === option.value"
            class="size-2 rounded-full bg-white"
          />
        </div>
      </UButton>
    </div>

    <p
      v-if="!user.email_notifications"
      class="text-xs text-muted px-1"
    >
      Enable email notifications above to receive reports.
    </p>
  </section>
</template>
