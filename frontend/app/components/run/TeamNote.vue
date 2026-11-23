<script setup lang="ts">
import type { RunSharedNote } from '~/types/run'

// A shared note, pinned under the agent that wrote it (tools/shared_state.py).
const props = defineProps<{
  note: RunSharedNote
  /** Seconds after the run tree started that it was written. */
  at?: number | null
  /** Tucked under its writer's card (the card sits on top of its upper edge). */
  attached?: boolean
}>()

const open = ref(false)
const long = computed(() => props.note.value.length > 160 || props.note.value.split('\n').length > 3)
</script>

<template>
  <div
    class="border border-amber-200 bg-amber-50 p-2.5 text-left text-xs leading-4 text-amber-950 dark:border-amber-800/60 dark:bg-amber-950/40 dark:text-amber-100"
    :class="attached ? '-mt-3 mx-2 rounded-b-lg pt-5' : 'w-full rounded-lg'"
    data-testid="team-note"
  >
    <p class="flex flex-wrap items-center gap-x-1.5">
      <UIcon
        name="i-lucide-sticky-note"
        class="size-3.5 shrink-0"
        aria-hidden="true"
      />
      <code class="font-mono font-semibold">{{ note.key }}</code>
      <span class="opacity-80">v{{ note.version }}<template v-if="at != null"> · +{{ at.toFixed(2) }} s</template></span>
    </p>
    <p
      class="mt-1 whitespace-pre-wrap wrap-break-word"
      :class="{ 'line-clamp-3': !open }"
    >
      {{ note.value }}
    </p>
    <button
      v-if="long"
      type="button"
      class="mt-1 font-medium underline underline-offset-2"
      :aria-expanded="open"
      @click="open = !open"
    >
      {{ open ? 'Show less' : 'Show all' }}
    </button>
  </div>
</template>
