<script setup lang="ts">
import type { PromptVersionSummary } from '~/types/prompt'
import { formatShortDate } from '~/utils/formatters'

/** A prompt's versions, newest first: which is live, which are drafts; open,
 * compare, release one (an earlier one: roll back). docs/PROMPT_LIBRARY_PLAN.md §8.3. */
defineProps<{
  templateId: string
  versions: PromptVersionSummary[]
  currentVersion: number
  /** Whether you may release a version (who manages the prompt). */
  canRelease?: boolean
  releasing?: number | null
  meId?: string
}>()

defineEmits<{
  release: [version: number]
  open: [version: number]
  discard: [version: number]
}>()
</script>

<template>
  <div class="rounded-2xl border border-default bg-default overflow-hidden">
    <div
      v-if="!versions.length"
      class="p-6 text-center text-sm text-toned"
    >
      No versions yet.
    </div>
    <ol
      v-else
      class="divide-y divide-default"
    >
      <li
        v-for="v in versions"
        :key="v.id"
        class="flex flex-wrap items-center gap-x-4 gap-y-2 px-4 py-3"
      >
        <div class="flex items-center gap-2.5 min-w-0 flex-1">
          <span
            class="size-2.5 rounded-full shrink-0"
            :class="v.version === currentVersion ? 'bg-success' : v.status === 'draft' ? 'bg-warning' : 'bg-accented'"
            aria-hidden="true"
          />
          <span class="text-sm font-semibold tabular-nums">v{{ v.version }}</span>
          <UBadge
            v-if="v.version === currentVersion"
            color="success"
            variant="outline"
            size="md"
          >
            Live
          </UBadge>
          <UBadge
            v-else-if="v.status === 'draft'"
            color="warning"
            variant="outline"
            size="md"
          >
            Draft
          </UBadge>
          <span class="text-sm truncate min-w-0">
            <template v-if="v.changelog">{{ v.changelog }}</template>
            <span
              v-else
              class="text-toned italic"
            >No note</span>
          </span>
        </div>
        <div class="flex items-center gap-1.5 text-xs text-toned shrink-0">
          <span class="mr-1.5">{{ formatShortDate(v.created_at) }}<template v-if="meId && v.created_by === meId"> · you</template></span>
          <UButton
            label="Open"
            :aria-label="`Open v${v.version}`"
            size="xs"
            color="neutral"
            variant="ghost"
            @click="$emit('open', v.version)"
          />
          <UButton
            v-if="v.version !== currentVersion"
            label="Compare"
            :aria-label="`Compare v${v.version} with the live version`"
            :to="`/prompt-library/${templateId}/compare?a=${currentVersion}&b=${v.version}`"
            size="xs"
            color="neutral"
            variant="ghost"
          />
          <UButton
            v-if="canRelease && v.version !== currentVersion"
            :label="v.status === 'draft' ? 'Release' : 'Release this'"
            :aria-label="`Make v${v.version} the live version`"
            icon="i-lucide-rocket"
            size="xs"
            variant="outline"
            :loading="releasing === v.version"
            @click="$emit('release', v.version)"
          />
          <UButton
            v-if="canRelease && v.status === 'draft'"
            icon="i-lucide-trash-2"
            :aria-label="`Discard draft v${v.version}`"
            size="xs"
            color="neutral"
            variant="ghost"
            @click="$emit('discard', v.version)"
          />
        </div>
      </li>
    </ol>
  </div>
</template>
