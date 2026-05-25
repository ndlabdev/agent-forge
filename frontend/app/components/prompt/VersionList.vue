<script setup lang="ts">
import type { PromptVersionSummary } from '~/types/prompt'
import { formatShortDate } from '~/utils/formatters'

defineProps<{
  versions: PromptVersionSummary[]
  currentVersion: number
}>()

defineEmits<{
  open: [version: number]
}>()
</script>

<template>
  <div class="rounded-xl border border-default bg-default overflow-hidden">
    <div class="flex items-center justify-between px-5 py-3 border-b border-default">
      <h2 class="text-base font-semibold">
        Version history
      </h2>
      <span class="text-xs text-muted">
        {{ versions.length }} version{{ versions.length !== 1 ? 's' : '' }}
      </span>
    </div>
    <div
      v-if="!versions.length"
      class="p-6 text-center text-sm text-muted"
    >
      No versions yet.
    </div>
    <ul v-else class="divide-y divide-default">
      <li
        v-for="v in versions"
        :key="v.id"
        class="flex items-center justify-between px-4 py-2.5 hover:bg-elevated/30 cursor-pointer"
        @click="$emit('open', v.version)"
      >
        <div class="flex items-center gap-3 min-w-0">
          <UBadge
            :color="v.version === currentVersion ? 'success' : 'neutral'"
            variant="subtle"
            size="xs"
          >
            v{{ v.version }}
          </UBadge>
          <span
            v-if="v.changelog"
            class="text-sm truncate max-w-md"
          >
            {{ v.changelog }}
          </span>
          <span
            v-else
            class="text-sm text-muted italic"
          >
            (no changelog)
          </span>
        </div>
        <div class="flex items-center gap-3 text-xs text-muted shrink-0">
          <span>~{{ v.estimated_tokens.toLocaleString() }} tokens</span>
          <span>{{ formatShortDate(v.created_at) }}</span>
        </div>
      </li>
    </ul>
  </div>
</template>
