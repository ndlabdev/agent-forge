<script setup lang="ts">
import type { PlatformKey } from '~/types/platform-key'

const props = defineProps<{
  platformKey: PlatformKey
}>()

const emit = defineEmits<{
  delete: []
}>()

const isExpired = computed(() =>
  props.platformKey.expires_at ? new Date(props.platformKey.expires_at) < new Date() : false
)
</script>

<template>
  <div class="flex items-center gap-4 px-4 sm:px-5 py-4">
    <div class="flex items-center justify-center size-10 rounded-xl shrink-0 bg-muted/50">
      <UIcon
        name="i-lucide-key-round"
        class="size-5 text-muted"
      />
    </div>

    <div class="flex-1 min-w-0 space-y-1.5">
      <div class="flex items-center gap-2">
        <span class="text-sm font-semibold truncate">{{ platformKey.name }}</span>
        <UBadge
          v-if="isExpired"
          color="error"
          variant="subtle"
          size="xs"
        >
          Expired
        </UBadge>
      </div>

      <div class="flex items-center gap-2 text-xs text-muted">
        <code class=" text-[11px] bg-muted/30 px-1.5 py-0.5 rounded">{{ platformKey.key_prefix }}...</code>
        <span class="hidden sm:inline">&middot;</span>
        <span class="hidden sm:inline">Created {{ formatTimeAgo(platformKey.created_at) }}</span>
        <template v-if="platformKey.last_used_at">
          <span>&middot;</span>
          <span>Used {{ formatTimeAgo(platformKey.last_used_at) }}</span>
        </template>
      </div>

      <div class="flex flex-wrap gap-1">
        <UBadge
          v-for="scope in platformKey.scopes"
          :key="scope"
          color="neutral"
          variant="subtle"
          size="xs"
        >
          {{ scope }}
        </UBadge>
        <UBadge
          :color="platformKey.org_id ? 'warning' : 'neutral'"
          variant="outline"
          size="xs"
          :icon="platformKey.org_id ? 'i-lucide-building-2' : 'i-lucide-user'"
          data-testid="key-space"
        >
          {{ platformKey.org_id ? `${platformKey.org_name ?? 'Organization'}'s agents` : 'Personal agents' }}
        </UBadge>
        <UBadge
          v-if="platformKey.agent_ids?.length"
          color="info"
          variant="subtle"
          size="xs"
          icon="i-lucide-plug"
        >
          {{ platformKey.agent_ids.length }} agent{{ platformKey.agent_ids.length === 1 ? '' : 's' }} only
        </UBadge>
      </div>
    </div>

    <UButton
      icon="i-lucide-trash-2"
      color="error"
      variant="ghost"
      size="sm"
      :aria-label="`Delete ${platformKey.name}`"
      class="shrink-0"
      @click="emit('delete')"
    />
  </div>
</template>
