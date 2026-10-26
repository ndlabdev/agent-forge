<script setup lang="ts">
import { useRecentActivityQuery } from '~/queries/useActivity'
import { groupActivity, groupLine, sentence, showsActor } from '~/utils/activity'

/** The latest changes in the selected space, grouped as on the Activity
 * page (docs/ACTIVITY_PLAN.md Q7). Nothing to show: nothing shown. */
const LINES = 5
const { data, isLoading } = useRecentActivityQuery()
const page = computed(() => data.value?.data)
const inOrg = computed(() => !!page.value?.space.org_id)
const groups = computed(() => groupActivity(page.value?.items ?? []).slice(0, LINES))
</script>

<template>
  <section
    v-if="isLoading || groups.length"
    class="rounded-xl border border-default bg-default overflow-hidden"
    aria-labelledby="dash-changes"
    data-testid="dashboard-recent-activity"
  >
    <div class="flex items-center justify-between px-4 sm:px-5 py-3 border-b border-default">
      <h2
        id="dash-changes"
        class="text-sm font-semibold"
      >
        What changed
      </h2>
      <UButton
        to="/activity"
        variant="link"
        color="neutral"
        size="xs"
        trailing-icon="i-lucide-arrow-right"
        label="All activity"
      />
    </div>
    <div
      v-if="isLoading"
      class="px-4 sm:px-5 py-3 space-y-3"
      aria-busy="true"
    >
      <USkeleton
        v-for="i in 3"
        :key="i"
        class="h-4 rounded"
        :class="i % 2 ? 'w-4/5' : 'w-3/5'"
      />
    </div>
    <ul
      v-else
      class="divide-y divide-default"
    >
      <li
        v-for="g in groups"
        :key="g.key"
        class="flex items-baseline gap-3 px-4 sm:px-5 py-2.5 text-sm"
        :class="g.tone === 'warning' ? 'bg-warning/10' : ''"
      >
        <p class="flex-1 min-w-0">
          <span
            v-if="showsActor(g, inOrg)"
            class="font-semibold"
          >{{ `${g.actor} ` }}</span>
          <ActivitySentence :parts="sentence(groupLine(g).parts, showsActor(g, inOrg))" />
        </p>
        <span class="text-xs text-toned tabular-nums shrink-0">{{ formatTimeAgo(g.last) }}</span>
      </li>
    </ul>
  </section>
</template>
