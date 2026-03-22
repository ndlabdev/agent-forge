<script setup lang="ts">
import { useRecentActivitiesQuery } from '~/queries/useOrgActivities'
import { getActivityBadgeColor, getActivityEventLabel, getActivityIcon, getActivityIconClass } from '~/utils/activityConstants'

const { data, isLoading } = useRecentActivitiesQuery(5)
const activities = computed(() => data.value?.data ?? [])
</script>

<template>
  <div class="rounded-xl border border-default bg-default overflow-hidden">
    <div class="flex items-center justify-between px-5 py-3.5 border-b border-default">
      <div class="flex items-center gap-2">
        <div class="flex items-center justify-center size-6 rounded-md bg-primary-500/10 dark:bg-primary-400/10">
          <UIcon
            name="i-lucide-activity"
            class="size-3.5 text-primary-500 dark:text-primary-400"
          />
        </div>
        <h3 class="text-sm font-semibold">
          Recent Activity
        </h3>
      </div>
      <NuxtLink to="/activity">
        <UButton
          variant="ghost"
          color="neutral"
          size="xs"
          trailing-icon="i-lucide-arrow-right"
        >
          View all
        </UButton>
      </NuxtLink>
    </div>

    <!-- Skeleton -->
    <div
      v-if="isLoading"
      class="divide-y divide-default"
    >
      <div
        v-for="i in 5"
        :key="i"
        class="px-5 py-3 flex items-center gap-3"
      >
        <USkeleton class="size-7 rounded-lg shrink-0" />
        <div class="flex-1 space-y-1.5">
          <div class="flex items-center gap-2">
            <USkeleton class="h-3.5 w-20 rounded" />
            <USkeleton class="h-4 w-12 rounded-full" />
          </div>
          <USkeleton class="h-3 w-3/5 rounded" />
        </div>
        <USkeleton class="h-3 w-10 rounded shrink-0" />
      </div>
    </div>

    <!-- Empty -->
    <div
      v-else-if="activities.length === 0"
      class="px-5 py-10 text-center"
    >
      <div class="flex items-center justify-center size-10 rounded-xl bg-muted/40 mx-auto mb-3">
        <UIcon
          name="i-lucide-activity"
          class="size-4.5 text-muted"
        />
      </div>
      <p class="text-xs font-medium">
        No activity yet
      </p>
      <p class="text-[11px] text-muted mt-0.5">
        Team actions will show up here
      </p>
    </div>

    <!-- List -->
    <div
      v-else
      class="divide-y divide-default"
    >
      <div
        v-for="activity in activities"
        :key="activity.id"
        class="flex items-center gap-3 px-5 py-3 transition-colors hover:bg-muted/30"
      >
        <!-- Event icon -->
        <div
          class="flex items-center justify-center size-7 rounded-lg shrink-0"
          :class="getActivityIconClass(activity.event_type)"
        >
          <UIcon
            :name="getActivityIcon(activity.event_type)"
            class="size-3.5"
          />
        </div>

        <!-- Content -->
        <div class="flex-1 min-w-0">
          <div class="flex items-center gap-1.5">
            <span class="text-xs font-semibold truncate">
              {{ activity.actor_name ?? 'Unknown' }}
            </span>
            <UBadge
              size="xs"
              variant="subtle"
              :color="getActivityBadgeColor(activity.event_type)"
            >
              {{ getActivityEventLabel(activity.event_type) }}
            </UBadge>
          </div>
          <p class="text-[11px] text-muted truncate mt-0.5">
            {{ activity.summary }}
          </p>
        </div>

        <!-- Time -->
        <span class="text-[11px] text-muted tabular-nums shrink-0">
          {{ formatTimeAgo(activity.created_at) }}
        </span>
      </div>
    </div>
  </div>
</template>
