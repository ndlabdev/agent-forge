<script setup lang="ts">
import type { RunGroup } from '~/types/run'
import { useRunGroupRunsQuery } from '~/queries/useRuns'
import { groupLink } from '~/utils/runs'
import { NuxtLink } from '#components'

// One piece of work on the runs page: a list, a conversation, a schedule's
// runs of the day — open it for its first runs and the way to the rest — or a
// run on its own, a link to it.
const props = defineProps<{ group: RunGroup }>()

const KIND = {
  list: { label: 'List', icon: 'i-lucide-table' },
  chat: { label: 'Chat', icon: 'i-lucide-message-square' },
  schedule: { label: 'Schedule', icon: 'i-lucide-calendar-clock' },
  run: { label: 'Run', icon: 'i-lucide-play' }
} as const

const g = computed(() => props.group)
const single = computed(() => g.value.kind === 'run')
const title = computed(() => g.value.kind === 'list'
  ? `${g.value.runs} row${g.value.runs === 1 ? '' : 's'}`
  : g.value.title || (g.value.kind === 'chat' ? 'A conversation' : 'A schedule'))

const plural = (n: number, one: string, many = `${one}s`) => `${n} ${n === 1 ? one : many}`
const outcome = computed(() => {
  const x = g.value
  if (x.waiting) return { text: 'Waiting for your approval', tone: 'text-warning' }
  if (x.running) return { text: x.runs > 1 ? `${x.running} running` : 'Running', tone: 'text-info' }
  if (single.value) {
    if (x.failed) return { text: 'Failed', tone: 'text-error' }
    if (x.stopped) return { text: 'Stopped', tone: 'text-toned' }
    return { text: 'Done', tone: 'text-success' }
  }
  const unit = x.kind === 'list' ? 'answered' : x.kind === 'chat' ? 'answered' : 'ran'
  if (x.failed && !x.done) return { text: x.runs > 1 ? `Failed ${x.failed} times` : 'Failed', tone: 'text-error' }
  const parts = [x.kind === 'chat' ? plural(x.done, 'message') + ' answered' : `${x.done} ${unit}`]
  if (x.failed) parts.push(`${x.failed} failed`)
  if (x.stopped) parts.push(`${x.stopped} stopped`)
  return { text: parts.join(', '), tone: x.failed ? 'text-warning' : 'text-success' }
})
const clock = computed(() => new Date(g.value.last_at).toLocaleTimeString(undefined, { hour: '2-digit', minute: '2-digit' }))

const open = ref(false)
const { data, isLoading } = useRunGroupRunsQuery(computed(() => open.value && !single.value ? g.value : null))
const inside = computed(() => data.value?.data ?? [])
const more = computed(() => ({
  list: 'Open the table',
  chat: 'Open the conversation',
  schedule: 'Every run of this schedule',
  run: 'Open the run'
})[g.value.kind])
const panelId = useId()
</script>

<template>
  <li
    class="border-b border-default last:border-b-0"
    :data-kind="g.kind"
    data-testid="run-group"
  >
    <component
      :is="single ? NuxtLink : 'button'"
      :to="single ? groupLink(g) : undefined"
      :type="single ? undefined : 'button'"
      :aria-expanded="single ? undefined : open"
      :aria-controls="single ? undefined : panelId"
      class="flex w-full flex-col gap-1 px-4 py-3 text-left text-sm hover:bg-elevated/50 focus-visible:outline-2 focus-visible:outline-primary sm:grid sm:grid-cols-[6.5rem_minmax(0,1fr)_14rem_5.5rem_4.5rem] sm:items-center sm:gap-x-3"
      @click="single ? undefined : (open = !open)"
    >
      <!-- What kind; on a phone, its time on the same line -->
      <span class="flex items-center gap-1.5 text-xs font-medium text-toned">
        <UIcon
          :name="KIND[g.kind].icon"
          class="size-3.5 shrink-0"
          aria-hidden="true"
        />{{ KIND[g.kind].label }}
        <span class="ms-auto flex items-center gap-1 tabular-nums sm:hidden">
          {{ clock }}
          <UIcon
            v-if="!single"
            name="i-lucide-chevron-down"
            class="size-4 transition-transform"
            :class="open && 'rotate-180'"
            aria-hidden="true"
          />
        </span>
      </span>
      <span class="min-w-0">
        <span class="block truncate font-semibold">{{ title }}</span>
        <span class="block truncate text-xs text-toned">{{ g.agent_name }}</span>
      </span>
      <span
        class="min-w-0 text-xs sm:text-sm"
        :class="outcome.tone"
      >
        <span class="font-medium">{{ outcome.text }}</span>
        <span
          v-if="g.credits"
          class="text-toned sm:hidden"
        > · {{ formatCredits(g.credits) }}</span>
        <span
          v-if="g.error && g.failed"
          class="block truncate text-xs text-toned"
          :title="g.error"
        >{{ g.error }}</span>
      </span>
      <span class="hidden text-right text-xs text-toned tabular-nums sm:block">{{ g.credits ? formatCredits(g.credits) : '' }}</span>
      <span class="hidden items-center justify-end gap-1 text-xs text-toned tabular-nums sm:flex">
        {{ clock }}
        <UIcon
          v-if="!single"
          name="i-lucide-chevron-down"
          class="size-4 transition-transform"
          :class="open && 'rotate-180'"
          aria-hidden="true"
        />
      </span>
    </component>

    <div
      v-if="open && !single"
      :id="panelId"
      class="space-y-1.5 bg-elevated/30 px-3 pb-3 pt-1 sm:pl-[8.25rem]"
    >
      <USkeleton
        v-if="isLoading"
        class="h-16 rounded-lg"
      />
      <template v-else>
        <NuxtLink
          v-for="run in inside"
          :key="run.id"
          :to="`/runs/${run.id}`"
          class="flex items-center gap-3 rounded-md px-2 py-1 text-xs hover:bg-elevated"
        >
          <span class="min-w-0 flex-1 truncate">{{ run.task }}</span>
          <RunStatusBadge
            :status="run.status"
            class="shrink-0"
          />
        </NuxtLink>
        <NuxtLink
          :to="groupLink(g)"
          class="inline-block px-2 pt-1 text-xs font-semibold text-primary hover:underline"
        >{{ more }}<template v-if="g.runs > inside.length && g.kind !== 'chat'">
          ({{ plural(g.runs, 'run') }})
        </template> →</NuxtLink>
      </template>
    </div>
  </li>
</template>
