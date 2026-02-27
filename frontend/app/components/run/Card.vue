<script setup lang="ts">
import type { RunOut } from '~/types/run'

defineProps<{ run: RunOut }>()
</script>

<template>
  <UCard>
    <NuxtLink :to="`/runs/${run.id}`" class="block">
      <div class="flex items-start justify-between gap-3">
        <div class="flex-1 min-w-0">
          <p class="text-sm font-medium line-clamp-2">{{ run.task }}</p>
          <div class="flex items-center gap-3 mt-2 text-xs text-muted flex-wrap">
            <span v-if="run.agent_name" class="flex items-center gap-1">
              <UIcon name="i-lucide-bot" class="w-3 h-3" />
              {{ run.agent_name }}
            </span>
            <span>{{ new Date(run.created_at).toLocaleString() }}</span>
            <span v-if="run.duration_ms">{{ formatDuration(run.duration_ms) }}</span>
            <span v-if="run.credits_used">{{ formatCredits(run.credits_used) }}</span>
          </div>
        </div>
        <RunStatusBadge :status="run.status" />
      </div>
    </NuxtLink>
  </UCard>
</template>
