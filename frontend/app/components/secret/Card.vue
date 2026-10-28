<script setup lang="ts">
import type { Secret } from '~/types/secret'
import { formatShortDate } from '~/utils/formatters'

const props = defineProps<{
  secret: Secret
}>()

defineEmits<{
  toggle: []
  delete: []
  edit: []
  makePersonal: []
}>()

// Why the buttons are off, when they are: the organization's secrets are its
// owner's and admins' to change (the server says can_manage).
const lockedReason = 'Only the organization\'s owner or an admin can change its secrets'
const canTakeBack = computed(() => props.secret.scope === 'org' && props.secret.can_manage && props.secret.added_by_you)
</script>

<template>
  <div class="flex items-center justify-between gap-4 px-4 py-3.5 sm:px-5">
    <div class="flex items-center gap-3.5 min-w-0">
      <div
        class="flex items-center justify-center size-10 rounded-xl shrink-0"
        :class="secret.is_active
          ? 'bg-violet-100 dark:bg-violet-900/30'
          : 'bg-muted/50'"
      >
        <UIcon
          name="i-lucide-lock-keyhole"
          class="size-5"
          :class="secret.is_active
            ? 'text-violet-600 dark:text-violet-400'
            : 'text-muted'"
        />
      </div>
      <div class="min-w-0">
        <div class="flex items-center gap-2 flex-wrap">
          <span class="text-sm font-semibold font-mono tracking-wide">
            {{ secret.name }}
          </span>
          <UBadge
            color="neutral"
            :variant="secret.is_active ? 'subtle' : 'outline'"
            size="md"
          >
            {{ secret.is_active ? 'Active' : 'Disabled' }}
          </UBadge>
        </div>
        <div class="flex items-center gap-1.5 mt-1">
          <span
            v-if="secret.description"
            class="text-xs text-muted truncate max-w-xs"
          >
            {{ secret.description }}
          </span>
          <span
            v-if="secret.description"
            class="text-xs text-muted"
          >&middot;</span>
          <UIcon
            name="i-lucide-calendar"
            class="size-3 text-muted"
          />
          <span class="text-xs text-muted">
            {{ formatShortDate(secret.created_at) }}
          </span>
          <span
            v-if="secret.browser_domains?.length"
            class="inline-flex items-center gap-1 min-w-0 text-xs text-muted"
            :title="`The Browser Agent may type it on: ${secret.browser_domains.join(', ')}`"
          >
            <UIcon
              name="i-lucide-app-window"
              class="size-3 shrink-0"
            />
            <span class="truncate">{{ secret.browser_domains.join(', ') }}</span>
          </span>
          <template v-if="secret.last_used_at">
            <span class="text-xs text-muted">&middot;</span>
            <UIcon
              name="i-lucide-activity"
              class="size-3 text-muted"
            />
            <span class="text-xs text-muted">
              Used {{ formatShortDate(secret.last_used_at) }}
            </span>
          </template>
        </div>
      </div>
    </div>

    <div class="flex items-center gap-1 shrink-0">
      <template v-if="secret.can_manage">
        <UTooltip
          v-if="canTakeBack"
          text="Make it yours again: only your agents will use it, not the organization's"
        >
          <UButton
            icon="i-lucide-user-round"
            :aria-label="`Make ${secret.name} yours again`"
            size="sm"
            variant="ghost"
            color="neutral"
            data-testid="secret-make-personal"
            @click="$emit('makePersonal')"
          />
        </UTooltip>
        <UTooltip text="Update value">
          <UButton
            icon="i-lucide-pencil"
            :aria-label="`Update the value of ${secret.name}`"
            size="sm"
            variant="ghost"
            color="neutral"
            @click="$emit('edit')"
          />
        </UTooltip>

        <UTooltip :text="secret.is_active ? 'Disable' : 'Enable'">
          <UButton
            :icon="secret.is_active ? 'i-lucide-pause' : 'i-lucide-play'"
            :aria-label="`${secret.is_active ? 'Disable' : 'Enable'} ${secret.name}`"
            size="sm"
            variant="ghost"
            color="neutral"
            @click="$emit('toggle')"
          />
        </UTooltip>

        <UTooltip text="Delete">
          <UButton
            icon="i-lucide-trash-2"
            :aria-label="`Delete ${secret.name}`"
            size="sm"
            variant="ghost"
            color="error"
            @click="$emit('delete')"
          />
        </UTooltip>
      </template>
      <UTooltip
        v-else
        :text="lockedReason"
      >
        <span
          class="inline-flex items-center gap-1 text-xs text-muted px-2"
          data-testid="secret-locked"
        >
          <UIcon
            name="i-lucide-lock"
            class="size-3.5"
          />
          View only
        </span>
      </UTooltip>
    </div>
  </div>
</template>
