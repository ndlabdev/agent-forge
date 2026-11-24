<script setup lang="ts">
import type { RunFilters } from '~/types/run'
import { useRunGroupsQuery } from '~/queries/useRuns'

// The runs page by piece of work, day by day, newest first (docs/RUNS_UI_PLAN.md §8).
const props = defineProps<{ filters: Pick<RunFilters, 'agent' | 'q'> }>()
const emit = defineEmits<{ empty: [boolean] }>()

const { data, isLoading, isError, error, refetch, hasNextPage, isFetchingNextPage, fetchNextPage }
  = useRunGroupsQuery(computed(() => props.filters))
const days = computed(() => data.value?.pages.flatMap(p => p.data) ?? [])
watch([isLoading, days], () => {
  if (!isLoading.value) emit('empty', !days.value.length)
}, { immediate: true })

function dayName(day: string): string {
  const d = new Date()
  const iso = (x: Date) => `${x.getFullYear()}-${String(x.getMonth() + 1).padStart(2, '0')}-${String(x.getDate()).padStart(2, '0')}`
  if (day === iso(d)) return 'Today'
  d.setDate(d.getDate() - 1)
  if (day === iso(d)) return 'Yesterday'
  return formatDay(day)
}
function summary(d: { groups: unknown[], runs: number, credits: number, failed: number }): string {
  const parts = [`${d.groups.length} ${d.groups.length === 1 ? 'thing' : 'things'}`]
  if (d.runs !== d.groups.length) parts[0] += `, ${d.runs} runs`
  if (d.credits) parts.push(formatCredits(d.credits))
  if (d.failed) parts.push(`${d.failed} didn't finish`)
  return parts.join(' · ')
}
</script>

<template>
  <div data-testid="run-groups">
    <div
      v-if="isLoading"
      class="space-y-2"
    >
      <USkeleton
        v-for="i in 6"
        :key="i"
        class="h-14 rounded-xl"
      />
    </div>
    <UAlert
      v-else-if="isError"
      color="error"
      variant="subtle"
      icon="i-lucide-circle-x"
      title="Couldn't load your runs"
      :description="getErrorMessage(error, '')"
      :actions="[{ label: 'Try again', color: 'neutral', variant: 'outline', onClick: () => { refetch() } }]"
    />
    <div
      v-else
      class="space-y-6"
    >
      <section
        v-for="d in days"
        :key="d.day"
        :aria-labelledby="`day-${d.day}`"
      >
        <div class="mb-2 flex flex-wrap items-baseline gap-x-3 px-1">
          <h2
            :id="`day-${d.day}`"
            class="text-sm font-semibold"
          >
            {{ dayName(d.day) }}
          </h2>
          <span class="text-xs text-toned">{{ summary(d) }}</span>
        </div>
        <ul class="overflow-hidden rounded-xl border border-default bg-default">
          <RunGroupRow
            v-for="g in d.groups"
            :key="`${g.kind}-${g.ref}`"
            :group="g"
          />
        </ul>
      </section>
      <div
        v-if="hasNextPage"
        class="flex justify-center"
      >
        <UButton
          variant="outline"
          color="neutral"
          :loading="isFetchingNextPage"
          icon="i-lucide-chevrons-down"
          @click="fetchNextPage()"
        >
          Earlier days
        </UButton>
      </div>
    </div>
  </div>
</template>
