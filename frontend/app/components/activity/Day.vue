<script setup lang="ts">
import type { ActivityDay } from '~/types/activity'
import type { ActivityGroup } from '~/utils/activity'
import { dayTitle, runsText } from '~/utils/activity'

/** One of the viewer's days that changed something: its runs (opening them
 * on the Runs page), then a line per person and kind. */
const props = defineProps<{
  date: string
  runs?: ActivityDay
  groups: ActivityGroup[]
  inOrg: boolean
  runsTo: string
  failedTo: string
}>()
const id = computed(() => `day-${props.date}`)
const title = computed(() => dayTitle(props.date))
const sub = computed(() => {
  if (!/^(Today|Yesterday)$/.test(title.value)) return ''
  const [y, m, d] = props.date.split('-').map(Number)
  return new Date(y!, m! - 1, d!).toLocaleDateString(undefined, { weekday: 'short', month: 'short', day: 'numeric' })
})
</script>

<template>
  <section
    :aria-labelledby="id"
    data-testid="activity-day"
  >
    <div class="flex flex-wrap items-baseline justify-between gap-x-4 gap-y-1 pb-2 border-b border-default">
      <h2
        :id="id"
        class="text-base font-semibold"
      >
        {{ title }}<span
          v-if="sub"
          class="ms-2 text-sm font-normal text-toned"
        >{{ sub }}</span>
      </h2>
      <p
        class="text-sm text-toned"
        data-testid="activity-day-runs"
      >
        <NuxtLink
          v-if="runs?.runs"
          :to="runsTo"
          class="underline decoration-default underline-offset-4 hover:decoration-current"
        >{{ runsText(runs) }}</NuxtLink>
        <template v-else>
          No runs
        </template>
        <template v-if="runs?.failed">
          ·
          <NuxtLink
            :to="failedTo"
            class="text-error font-semibold underline decoration-error/40 underline-offset-4 hover:decoration-current"
          >{{ runs.failed }} failed</NuxtLink>
        </template>
      </p>
    </div>
    <ul class="divide-y divide-default">
      <ActivityLine
        v-for="g in groups"
        :key="g.key"
        :group="g"
        :in-org="inOrg"
      />
    </ul>
  </section>
</template>
