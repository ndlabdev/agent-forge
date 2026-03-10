<script setup lang="ts">
import { useAdminAgentsQuery, useAdminModerateAgentMutation } from '~/queries/useAdmin'
import { formatDateTimeShort } from '~/utils/formatters'
import { MODEL_LABELS } from '~/utils/constants'
import { getErrorMessage } from '~/utils/error'

definePageMeta({ layout: 'admin', middleware: 'admin' })

const toast = useToast()

const search = ref('')
const searchDebounced = refDebounced(search, 400)

const params = computed(() => ({
  ...(searchDebounced.value ? { search: searchDebounced.value } : {})
}))

const { data, isLoading, hasNextPage, fetchNextPage, isFetchingNextPage } = useAdminAgentsQuery(params)
const agents = computed(() => data.value?.pages.flatMap(p => p.data) ?? [])
const total = computed(() => data.value?.pages[0]?.meta?.total ?? 0)

const { mutateAsync: moderate } = useAdminModerateAgentMutation()

async function toggleAgent(agentId: string, field: 'is_active' | 'is_public', current: boolean) {
  try {
    await moderate({ agentId, [field]: !current })
    toast.add({ title: 'Agent updated', color: 'success' })
  } catch (err: unknown) {
    toast.add({ title: 'Failed', description: getErrorMessage(err), color: 'error' })
  }
}
</script>

<template>
  <UDashboardPanel id="admin-agents">
    <template #header>
      <UDashboardNavbar title="Agent Moderation">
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
            placeholder="Search agents..."
            class="flex-1 min-w-48"
            size="sm"
          />
          <UBadge
            v-if="total"
            color="neutral"
            variant="subtle"
            size="sm"
          >
            {{ total }} agents
          </UBadge>
        </div>

        <div
          v-if="isLoading"
          class="space-y-2"
        >
          <USkeleton
            v-for="i in 6"
            :key="i"
            class="h-16 rounded-xl"
          />
        </div>

        <div
          v-else-if="agents.length"
          class="rounded-xl border border-default bg-default divide-y divide-default overflow-hidden"
        >
          <div
            v-for="agent in agents"
            :key="agent.id"
            class="flex items-center gap-3 px-4 py-3 sm:px-5"
          >
            <div class="flex items-center justify-center size-9 rounded-lg bg-muted/50 shrink-0">
              <UIcon
                name="i-lucide-bot"
                class="size-4.5"
                :class="agent.is_active ? 'text-primary' : 'text-muted'"
              />
            </div>

            <div class="flex-1 min-w-0">
              <div class="flex items-center gap-2 flex-wrap">
                <span class="text-sm font-medium truncate">
                  {{ agent.name }}
                </span>
                <UBadge
                  color="neutral"
                  variant="subtle"
                  size="xs"
                >
                  {{ MODEL_LABELS[agent.model_preference] || agent.model_preference }}
                </UBadge>
                <UBadge
                  v-if="agent.is_public"
                  color="info"
                  variant="subtle"
                  size="xs"
                >
                  Public
                </UBadge>
                <UBadge
                  v-if="!agent.is_active"
                  color="error"
                  variant="subtle"
                  size="xs"
                >
                  Disabled
                </UBadge>
              </div>
              <div class="flex items-center gap-2 mt-0.5 text-xs text-muted flex-wrap">
                <span>{{ agent.owner_email }}</span>
                <span>&middot;</span>
                <span>{{ agent.total_runs }} runs</span>
                <span>&middot;</span>
                <span>{{ formatDateTimeShort(agent.created_at) }}</span>
              </div>
            </div>

            <div class="flex items-center gap-1 shrink-0">
              <UTooltip :text="agent.is_active ? 'Deactivate' : 'Activate'">
                <UButton
                  :icon="agent.is_active ? 'i-lucide-power-off' : 'i-lucide-power'"
                  size="xs"
                  variant="ghost"
                  :color="agent.is_active ? 'error' : 'success'"
                  @click="toggleAgent(agent.id, 'is_active', agent.is_active)"
                />
              </UTooltip>
              <UTooltip
                v-if="agent.is_public"
                text="Remove from marketplace"
              >
                <UButton
                  icon="i-lucide-eye-off"
                  size="xs"
                  variant="ghost"
                  color="neutral"
                  @click="toggleAgent(agent.id, 'is_public', agent.is_public)"
                />
              </UTooltip>
            </div>
          </div>
        </div>

        <div
          v-else
          class="rounded-xl border border-dashed border-default p-8 text-center"
        >
          <UIcon
            name="i-lucide-bot"
            class="size-8 text-muted mx-auto"
          />
          <p class="text-sm font-medium mt-3">
            No agents found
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
