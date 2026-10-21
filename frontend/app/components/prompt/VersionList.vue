<script setup lang="ts">
import type { PromptVersionSummary } from '~/types/prompt'
import { formatShortDate } from '~/utils/formatters'

defineProps<{
  versions: PromptVersionSummary[]
  currentVersion: number
  /** Whether you may release a version (who manages the prompt). */
  canRelease?: boolean
  releasing?: number | null
}>()

defineEmits<{
  release: [version: number]
}>()
</script>

<template>
  <div class="rounded-xl border border-default bg-default overflow-hidden">
    <div class="flex items-center justify-between px-5 py-3 border-b border-default">
      <h2 class="text-base font-semibold">
        Version history
      </h2>
      <span class="text-xs text-toned">
        {{ versions.length }} version{{ versions.length !== 1 ? 's' : '' }}
      </span>
    </div>
    <div
      v-if="!versions.length"
      class="p-6 text-center text-sm text-toned"
    >
      No versions yet.
    </div>
    <ul
      v-else
      class="divide-y divide-default"
    >
      <li
        v-for="v in versions"
        :key="v.id"
        class="flex flex-wrap items-center justify-between gap-x-4 gap-y-1.5 px-4 py-2.5"
      >
        <div class="flex items-center gap-2.5 min-w-0">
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
          <span
            v-if="v.changelog"
            class="text-sm truncate max-w-md"
          >
            {{ v.changelog }}
          </span>
          <span
            v-else
            class="text-sm text-toned italic"
          >
            (no changelog)
          </span>
        </div>
        <div class="flex items-center gap-3 text-xs text-toned shrink-0">
          <span>~{{ v.estimated_tokens.toLocaleString() }} tokens</span>
          <span>{{ formatShortDate(v.created_at) }}</span>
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
        </div>
      </li>
    </ul>
  </div>
</template>
