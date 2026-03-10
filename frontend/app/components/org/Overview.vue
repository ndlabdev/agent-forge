<script setup lang="ts">
import type { OrgOut } from '~/types/org'
import { getTier } from '~/utils/constants'

const props = defineProps<{
  org: OrgOut
  memberCount: number
  isOwner: boolean
}>()

const tier = computed(() => getTier(props.org.tier))

const createdAt = computed(() =>
  new Date(props.org.created_at).toLocaleDateString('en-US', { month: 'long', year: 'numeric' })
)
</script>

<template>
  <div class="rounded-xl border border-default bg-default overflow-hidden">
    <!-- Header -->
    <div class="relative overflow-hidden">
      <div class="absolute inset-0 bg-linear-to-br from-indigo-500/8 to-purple-500/8 dark:from-indigo-500/15 dark:to-purple-500/15" />
      <div class="relative px-5 py-5 sm:px-6 sm:py-6">
        <div class="flex items-start gap-4">
          <div class="flex items-center justify-center size-12 sm:size-14 rounded-2xl bg-linear-to-br from-indigo-500 to-purple-600 shrink-0 shadow-lg shadow-indigo-500/20">
            <UIcon
              name="i-lucide-building-2"
              class="size-6 sm:size-7 text-white"
            />
          </div>
          <div class="flex-1 min-w-0">
            <div class="flex items-center gap-2 flex-wrap">
              <h2 class="text-lg sm:text-xl font-bold truncate">
                {{ org.name }}
              </h2>
              <UBadge
                :color="tier.color"
                variant="subtle"
                size="xs"
                class="shrink-0"
              >
                <UIcon
                  :name="tier.icon"
                  class="size-3 mr-0.5"
                />
                {{ tier.label }}
              </UBadge>
            </div>
            <p class="text-sm text-muted mt-0.5 truncate">
              {{ org.slug }}
            </p>
          </div>
        </div>
      </div>
    </div>

    <!-- Stats grid -->
    <div class="grid grid-cols-2 sm:grid-cols-4 border-t border-default">
      <div class="px-4 py-4 sm:px-5 text-center border-r border-default">
        <p class="text-xl sm:text-2xl font-bold tabular-nums">
          {{ org.credits.toLocaleString() }}
        </p>
        <p class="text-xs text-muted mt-0.5">
          Credits
        </p>
      </div>
      <div class="px-4 py-4 sm:px-5 text-center sm:border-r border-default">
        <p class="text-xl sm:text-2xl font-bold tabular-nums">
          {{ memberCount }}
        </p>
        <p class="text-xs text-muted mt-0.5">
          Members
        </p>
      </div>
      <div class="px-4 py-4 sm:px-5 text-center border-r border-t sm:border-t-0 border-default">
        <p class="text-sm font-semibold">
          {{ isOwner ? 'Owner' : 'Member' }}
        </p>
        <p class="text-xs text-muted mt-0.5">
          Your Role
        </p>
      </div>
      <div class="px-4 py-4 sm:px-5 text-center border-t sm:border-t-0 border-default">
        <p class="text-sm font-semibold tabular-nums">
          {{ createdAt }}
        </p>
        <p class="text-xs text-muted mt-0.5">
          Created
        </p>
      </div>
    </div>
  </div>
</template>
