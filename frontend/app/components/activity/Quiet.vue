<script setup lang="ts">
import { rangeTitle } from '~/utils/activity'

/** Days in a row that changed nothing, as one line: their runs, opening them. */
const props = defineProps<{ from: string, to: string, runs: number, failed: number, runsTo?: string, failedTo?: string }>()
const title = computed(() => rangeTitle(props.from, props.to))
</script>

<template>
  <div
    class="flex flex-wrap items-baseline justify-between gap-x-4 gap-y-1 rounded-xl border border-dashed border-accented px-4 py-3 text-sm"
    data-testid="activity-quiet"
  >
    <p>
      <span class="font-semibold text-highlighted">{{ title }}</span>
      <span class="text-toned"> · nothing changed</span>
    </p>
    <p class="text-toned">
      <template v-if="!runs">
        No runs
      </template>
      <NuxtLink
        v-else
        :to="runsTo"
        class="underline decoration-default underline-offset-4 hover:decoration-current"
      >{{ runs }} run{{ runs === 1 ? '' : 's' }}</NuxtLink>
      <template v-if="failed">
        ·
        <NuxtLink
          :to="failedTo"
          class="text-error font-semibold underline decoration-error/40 underline-offset-4 hover:decoration-current"
        >{{ failed }} failed</NuxtLink>
      </template>
    </p>
  </div>
</template>
