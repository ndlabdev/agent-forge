<script setup lang="ts">
import type { OrgActivityFilters } from '~/types/org-activity'
import { useOrgActivitiesQuery } from '~/queries/useOrgActivities'

definePageMeta({ middleware: 'auth' })

const filters = reactive<OrgActivityFilters>({})

const { data, isLoading, hasNextPage, isFetchingNextPage, fetchNextPage } = useOrgActivitiesQuery(filters)

const activities = computed(() =>
  data.value?.pages.flatMap(p => p.data) ?? []
)

const total = computed(() => data.value?.pages[0]?.meta?.total ?? 0)
</script>

<template>
  <UDashboardPanel id="activity">
    <template #header>
      <UDashboardNavbar>
        <template #leading>
          <UDashboardSidebarCollapse />
        </template>

        <template #title>
          <div class="flex items-center gap-2.5">
            <div class="flex items-center justify-center size-8 rounded-lg bg-primary-500/10 dark:bg-primary-400/10">
              <UIcon
                name="i-lucide-activity"
                class="size-4 text-primary-500 dark:text-primary-400"
              />
            </div>
            <div>
              <h1 class="text-sm font-semibold leading-tight">
                Activity Feed
              </h1>
              <p
                v-if="total > 0"
                class="text-[11px] text-muted tabular-nums"
              >
                {{ total.toLocaleString() }} events
              </p>
            </div>
          </div>
        </template>
      </UDashboardNavbar>
    </template>

    <template #body>
      <div class="max-w-3xl space-y-4">
        <ActivityFilterBar v-model:target-type="filters.targetType" />

        <div class="rounded-xl border border-default bg-default overflow-hidden">
          <ActivityList
            :activities="activities"
            :has-next-page="hasNextPage"
            :is-fetching-next-page="isFetchingNextPage"
            :is-loading="isLoading"
            @load-more="fetchNextPage()"
          />
        </div>
      </div>
    </template>
  </UDashboardPanel>
</template>
