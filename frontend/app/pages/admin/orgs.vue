<script setup lang="ts">
import { useAdminOrgsQuery } from '~/queries/useAdmin'
import { formatDateTimeShort } from '~/utils/formatters'

definePageMeta({ layout: 'admin', middleware: 'admin' })

const search = ref('')
const searchDebounced = refDebounced(search, 400)

const params = computed(() => ({
  ...(searchDebounced.value ? { search: searchDebounced.value } : {})
}))

const { data, isLoading, hasNextPage, fetchNextPage, isFetchingNextPage } = useAdminOrgsQuery(params)
const orgs = computed(() => data.value?.pages.flatMap(p => p.data) ?? [])
const total = computed(() => data.value?.pages[0]?.meta?.total ?? 0)
</script>

<template>
  <UDashboardPanel id="admin-orgs">
    <template #header>
      <UDashboardNavbar title="Organizations">
        <template #leading>
          <UDashboardSidebarCollapse />
        </template>
      </UDashboardNavbar>
    </template>

    <template #body>
      <div class="max-w-5xl space-y-4">
        <div class="flex items-center gap-3">
          <UInput
            v-model="search"
            icon="i-lucide-search"
            placeholder="Search orgs..."
            class="flex-1 min-w-48"
            size="sm"
          />
          <UBadge
            v-if="total"
            color="neutral"
            variant="subtle"
            size="sm"
          >
            {{ total }} orgs
          </UBadge>
        </div>

        <div
          v-if="isLoading"
          class="space-y-2"
        >
          <USkeleton
            v-for="i in 5"
            :key="i"
            class="h-16 rounded-xl"
          />
        </div>

        <div
          v-else-if="orgs.length"
          class="rounded-xl border border-default bg-default divide-y divide-default overflow-hidden"
        >
          <div
            v-for="org in orgs"
            :key="org.id"
            class="flex items-center gap-3 px-4 py-3 sm:px-5"
          >
            <div class="flex items-center justify-center size-9 rounded-lg bg-muted/50 shrink-0">
              <UIcon
                name="i-lucide-building-2"
                class="size-4.5 text-muted"
              />
            </div>

            <div class="flex-1 min-w-0">
              <div class="flex items-center gap-2 flex-wrap">
                <span class="text-sm font-medium">
                  {{ org.name }}
                </span>
                <UBadge
                  color="neutral"
                  variant="subtle"
                  size="xs"
                >
                  {{ org.tier }}
                </UBadge>
                <UBadge
                  v-if="!org.is_active"
                  color="error"
                  variant="subtle"
                  size="xs"
                >
                  Inactive
                </UBadge>
              </div>
              <div class="flex items-center gap-2 mt-0.5 text-xs text-muted flex-wrap">
                <span class="font-mono">{{ org.slug }}</span>
                <span>&middot;</span>
                <span>Owner: {{ org.owner_email }}</span>
                <span>&middot;</span>
                <span>{{ org.member_count }} members</span>
                <span>&middot;</span>
                <span>{{ org.credits }} credits</span>
                <span>&middot;</span>
                <span>{{ formatDateTimeShort(org.created_at) }}</span>
              </div>
            </div>
          </div>
        </div>

        <div
          v-else
          class="rounded-xl border border-dashed border-default p-8 text-center"
        >
          <UIcon
            name="i-lucide-building-2"
            class="size-8 text-muted mx-auto"
          />
          <p class="text-sm font-medium mt-3">
            No organizations found
          </p>
        </div>

        <div
          v-if="hasNextPage"
          class="flex justify-center"
        >
          <UButton
            label="Load more"
            icon="i-lucide-chevron-down"
            variant="ghost"
            color="neutral"
            :loading="isFetchingNextPage"
            @click="fetchNextPage()"
          />
        </div>
      </div>
    </template>
  </UDashboardPanel>
</template>
