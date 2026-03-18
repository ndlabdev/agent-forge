<script setup lang="ts">
import { useWebhookDeliveriesQuery } from '~/queries/useWebhooks'
import { formatDateTimeShort } from '~/utils/formatters'

const props = defineProps<{ agentId: string }>()

const { data, isLoading, hasNextPage, fetchNextPage, isFetchingNextPage } = useWebhookDeliveriesQuery(() => props.agentId)
const deliveries = computed(() => data.value?.pages.flatMap(p => p.data) ?? [])
const total = computed(() => data.value?.pages[0]?.meta?.total ?? 0)
</script>

<template>
  <div class="space-y-3">
    <div class="flex items-center gap-2 px-1">
      <h3 class="text-sm font-semibold">
        Delivery Log
      </h3>
      <UBadge
        v-if="total"
        color="neutral"
        variant="subtle"
        size="xs"
      >
        {{ total }}
      </UBadge>
    </div>

    <!-- Loading -->
    <USkeleton
      v-if="isLoading"
      class="h-32 rounded-xl"
    />

    <!-- Deliveries List -->
    <div
      v-else-if="deliveries.length"
      class="space-y-3"
    >
      <div class="rounded-xl border border-default bg-default divide-y divide-default overflow-hidden">
        <div
          v-for="d in deliveries"
          :key="d.id"
          class="flex items-center gap-3 px-4 py-3"
        >
          <div
            class="flex items-center justify-center size-8 rounded-lg shrink-0"
            :class="d.success ? 'bg-emerald-100 dark:bg-emerald-900/30' : 'bg-red-100 dark:bg-red-900/30'"
          >
            <UIcon
              :name="d.success ? 'i-lucide-check' : 'i-lucide-x'"
              class="size-4"
              :class="d.success ? 'text-emerald-600 dark:text-emerald-400' : 'text-red-500'"
            />
          </div>
          <div class="flex-1 min-w-0">
            <div class="flex items-center gap-2 flex-wrap">
              <span class="text-xs font-mono font-medium">
                {{ d.event }}
              </span>
              <UBadge
                v-if="d.status_code"
                :color="d.success ? 'success' : 'error'"
                variant="subtle"
                size="xs"
              >
                {{ d.status_code }}
              </UBadge>
              <span
                v-if="d.duration_ms"
                class="text-xs text-muted"
              >
                {{ d.duration_ms }}ms
              </span>
            </div>
            <div class="flex items-center gap-1.5 mt-0.5">
              <span class="text-xs text-muted">
                {{ formatDateTimeShort(d.created_at) }}
              </span>
              <template v-if="d.error_message">
                <span class="text-xs text-muted">&middot;</span>
                <span class="text-xs text-red-500 truncate">
                  {{ d.error_message }}
                </span>
              </template>
            </div>
          </div>
          <NuxtLink
            v-if="d.run_id"
            :to="`/runs/${d.run_id}`"
            class="shrink-0"
          >
            <UButton
              icon="i-lucide-external-link"
              size="xs"
              variant="ghost"
              color="neutral"
            />
          </NuxtLink>
        </div>
      </div>

      <!-- Load more -->
      <div
        v-if="hasNextPage"
        class="flex justify-center"
      >
        <UButton
          icon="i-lucide-chevrons-down"
          size="xs"
          color="neutral"
          variant="ghost"
          :loading="isFetchingNextPage"
          @click="fetchNextPage()"
        >
          Load more
        </UButton>
      </div>
    </div>

    <!-- Empty -->
    <div
      v-else
      class="rounded-xl border border-dashed border-default p-6 text-center"
    >
      <UIcon
        name="i-lucide-webhook"
        class="size-6 text-muted mx-auto"
      />
      <p class="text-xs text-muted mt-2">
        No webhook deliveries yet. They will appear here after an agent run triggers a callback.
      </p>
    </div>
  </div>
</template>
