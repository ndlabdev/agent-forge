<script setup lang="ts">
import type { OrgActivity } from '~/types/org-activity'
import { getActivityBadgeColor, getActivityEventLabel, getActivityIcon, getActivityIconClass } from '~/utils/activityConstants'

const props = defineProps<{
  activity: OrgActivity
  showTimeline?: boolean
}>()

const targetRoutes: Record<string, (id: string) => string> = {
  run: id => `/runs/${id}`,
  agent: id => `/agents/${id}`,
  workflow: id => `/workflows/${id}`,
}

const hasLink = computed(() =>
  !!(props.activity.target_id && targetRoutes[props.activity.target_type]),
)

const targetRoute = computed(() => {
  const fn = targetRoutes[props.activity.target_type]
  return fn && props.activity.target_id ? fn(props.activity.target_id) : undefined
})
</script>

<template>
  <div class="group relative flex gap-3.5 px-4 sm:px-5 py-3.5">
    <!-- Timeline connector -->
    <div
      v-if="showTimeline"
      class="absolute left-8.25 sm:left-9.25 top-13 bottom-0 w-px bg-default"
    />

    <!-- Icon column -->
    <div class="relative shrink-0 mt-0.5">
      <div
        class="flex items-center justify-center size-8 rounded-lg"
        :class="getActivityIconClass(activity.event_type)"
      >
        <UIcon
          :name="getActivityIcon(activity.event_type)"
          class="size-4"
        />
      </div>
    </div>

    <!-- Content -->
    <div class="flex-1 min-w-0 space-y-1">
      <!-- Header: actor + badge + time -->
      <div class="flex items-center gap-2 flex-wrap">
        <span class="text-sm font-semibold truncate">
          {{ activity.actor_name ?? 'Unknown' }}
        </span>

        <UBadge
          size="xs"
          variant="subtle"
          :color="getActivityBadgeColor(activity.event_type)"
        >
          {{ getActivityEventLabel(activity.event_type) }}
        </UBadge>

        <span class="text-[11px] text-muted tabular-nums ml-auto shrink-0">
          {{ formatTimeAgo(activity.created_at) }}
        </span>
      </div>

      <!-- Summary text -->
      <p class="text-[13px] text-muted leading-relaxed">
        {{ activity.summary }}
      </p>

      <!-- Target link pill -->
      <NuxtLink
        v-if="hasLink"
        :to="targetRoute"
        class="inline-flex items-center gap-1.5 mt-0.5 px-2.5 py-1 rounded-lg border border-default bg-default hover:bg-muted/50 transition-colors text-xs font-medium group/link"
      >
        <UIcon
          :name="getActivityIcon(activity.event_type)"
          class="size-3 text-muted"
        />
        <span class="truncate max-w-48">{{ activity.target_name ?? activity.target_id }}</span>
        <UIcon
          name="i-lucide-arrow-up-right"
          class="size-3 text-muted opacity-0 group-hover/link:opacity-100 transition-opacity"
        />
      </NuxtLink>
    </div>
  </div>
</template>
