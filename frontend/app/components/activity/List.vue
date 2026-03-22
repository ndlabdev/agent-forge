<script setup lang="ts">
import type { OrgActivity } from '~/types/org-activity'

defineProps<{
  activities: OrgActivity[]
  hasNextPage?: boolean
  isFetchingNextPage?: boolean
  isLoading?: boolean
}>()

const emit = defineEmits<{
  loadMore: []
}>()
</script>

<template>
  <!-- Skeleton -->
  <div
    v-if="isLoading"
    class="p-4 sm:p-5 space-y-5"
  >
    <div
      v-for="i in 5"
      :key="i"
      class="flex gap-3.5"
    >
      <USkeleton class="size-8 rounded-lg shrink-0" />
      <div class="flex-1 space-y-2">
        <div class="flex items-center gap-2">
          <USkeleton class="h-4 w-28 rounded" />
          <USkeleton class="h-5 w-14 rounded-full" />
          <USkeleton class="h-3 w-14 rounded ml-auto" />
        </div>
        <USkeleton
          class="h-3.5 rounded"
          :class="i % 2 === 0 ? 'w-4/5' : 'w-3/5'"
        />
        <USkeleton
          v-if="i % 3 === 0"
          class="h-7 w-32 rounded-lg"
        />
      </div>
    </div>
  </div>

  <!-- Empty state -->
  <div
    v-else-if="activities.length === 0"
    class="px-5 py-16 text-center"
  >
    <div class="flex items-center justify-center size-14 rounded-2xl bg-muted/40 mx-auto mb-4">
      <UIcon
        name="i-lucide-activity"
        class="size-6 text-muted"
      />
    </div>
    <p class="text-sm font-semibold">
      No activity yet
    </p>
    <p class="text-xs text-muted mt-1.5 max-w-xs mx-auto leading-relaxed">
      Team actions like creating agents, running tasks, and managing members will appear here.
    </p>
  </div>

  <!-- Activity timeline -->
  <template v-else>
    <div class="divide-y divide-default">
      <ActivityItem
        v-for="(activity, index) in activities"
        :key="activity.id"
        :activity="activity"
        :show-timeline="index < activities.length - 1 || hasNextPage"
      />
    </div>

    <!-- Load more -->
    <div
      v-if="hasNextPage"
      class="px-5 py-3.5 flex justify-center border-t border-default"
    >
      <UButton
        variant="ghost"
        color="neutral"
        size="sm"
        icon="i-lucide-chevrons-down"
        :loading="isFetchingNextPage"
        @click="emit('loadMore')"
      >
        Load older activity
      </UButton>
    </div>
  </template>
</template>
