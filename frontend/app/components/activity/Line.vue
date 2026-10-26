<script setup lang="ts">
import type { ActivityGroup } from '~/utils/activity'
import { groupLine, groupTime, kindOf, sentence, showsActor } from '~/utils/activity'

/** One line of the timeline: what one person did of one kind that day
 * (docs/ACTIVITY_PLAN.md §10). Up to SHOWN details show at once; more open
 * on demand. */
const props = defineProps<{ group: ActivityGroup, inOrg: boolean }>()
const SHOWN = 3

const kind = computed(() => kindOf(props.group.kind))
const named = computed(() => showsActor(props.group, props.inOrg))
const line = computed(() => groupLine(props.group))
// "Bob Tran turned on …" reads on one line; a line that starts with a thing's
// name ("DR Test: made and …") has its person above it.
const above = computed(() => named.value && !!(line.value.parts[0]?.to || line.value.parts[0]?.strong))
const headline = computed(() => sentence(line.value.parts, named.value && !above.value))
const details = computed(() => line.value.details)
const open = ref(false)
const shown = computed(() => (open.value ? details.value : details.value.slice(0, SHOWN)))
const id = useId()
const tile = computed(() => props.group.tone === 'error'
  ? 'text-error bg-error/10'
  : props.group.tone === 'warning' ? 'text-warning bg-warning/15' : kind.value.tint)
</script>

<template>
  <li
    class="grid grid-cols-[2rem_minmax(0,1fr)] sm:grid-cols-[2rem_minmax(0,1fr)_auto] gap-x-3 gap-y-0.5 py-3"
    data-testid="activity-line"
  >
    <span
      class="row-span-2 sm:row-span-1 grid place-items-center size-8 rounded-lg"
      :class="tile"
    >
      <UIcon
        :name="group.tone === 'error' ? 'i-lucide-triangle-alert' : kind.icon"
        class="size-4"
      />
      <span class="sr-only">{{ kind.label }}</span>
    </span>
    <div class="min-w-0 text-[15px] leading-relaxed">
      <p
        v-if="above"
        class="text-sm font-semibold text-toned"
      >
        {{ group.actor }}
      </p>
      <p>
        <span
          v-if="named && !above"
          class="font-semibold text-highlighted"
        >{{ group.actor }}</span>
        <template v-if="named && !above">
          {{ ' ' }}
        </template>
        <ActivitySentence :parts="headline" />
      </p>
      <ul
        v-if="details.length"
        :id="id"
        class="mt-1.5 space-y-1 text-sm text-toned"
      >
        <li
          v-for="row in shown"
          :key="row.key"
          class="flex gap-2"
        >
          <span
            aria-hidden="true"
            class="mt-2 size-1 rounded-full bg-current shrink-0"
          />
          <ActivitySentence
            :parts="sentence(row.parts, false)"
            class="min-w-0"
          />
        </li>
      </ul>
      <UButton
        v-if="details.length > SHOWN"
        size="xs"
        variant="link"
        color="neutral"
        class="px-0 mt-1 underline underline-offset-2"
        :aria-expanded="open"
        :aria-controls="id"
        :label="open ? 'Show fewer' : `Show ${details.length - SHOWN} more`"
        @click="open = !open"
      />
    </div>
    <span class="col-start-2 sm:col-start-3 sm:row-start-1 text-xs sm:text-sm text-toned tabular-nums whitespace-nowrap sm:pt-0.5">{{ groupTime(group) }}</span>
  </li>
</template>
