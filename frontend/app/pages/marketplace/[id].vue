<script setup lang="ts">
import { useMarketplaceAgentQuery, useCloneAgentMutation } from '~/queries/useMarketplace'

definePageMeta({ middleware: 'auth' })

const route = useRoute()
const agentId = computed(() => route.params.id as string)

const { data: agentData, isLoading } = useMarketplaceAgentQuery(agentId)
const agent = computed(() => agentData.value?.data)

// Clone
const { mutateAsync: cloneAgent, isPending: isCloning } = useCloneAgentMutation()
const toast = useToast()

async function handleClone() {
  try {
    const result = await cloneAgent(agentId.value)
    toast.add({ title: 'Agent cloned', description: 'The agent has been added to your collection.', color: 'success' })
    await navigateTo(`/agents/${result.data.id}`)
  } catch (err: unknown) {
    const msg = getErrorMessage(err, 'Failed to clone agent.')
    toast.add({ title: 'Error', description: msg, color: 'error' })
  }
}

// Tabs
const activeTab = ref('reviews')
const tabs = [
  { label: 'Reviews', value: 'reviews', icon: 'i-lucide-message-square' },
  { label: 'Details', value: 'details', icon: 'i-lucide-info' }
]
</script>

<template>
  <UDashboardPanel :id="`marketplace-${agentId}`">
    <template #header>
      <UDashboardNavbar>
        <template #leading>
          <UDashboardSidebarCollapse />
          <UButton
            variant="ghost"
            color="neutral"
            icon="i-lucide-arrow-left"
            size="sm"
            to="/marketplace"
          />
          <USeparator
            orientation="vertical"
            class="h-5 mx-1"
          />
          <span class="text-sm font-semibold truncate max-w-48">{{ agent?.name ?? 'Agent' }}</span>
        </template>

        <template #trailing>
          <UButton
            v-if="agent"
            icon="i-lucide-copy-plus"
            :loading="isCloning"
            size="sm"
            variant="soft"
            @click="handleClone"
          >
            Clone
          </UButton>
        </template>
      </UDashboardNavbar>
    </template>

    <template #body>
      <!-- Loading skeleton -->
      <div
        v-if="isLoading"
        class="space-y-6"
      >
        <div class="rounded-2xl border border-gray-200 dark:border-gray-800 p-6 space-y-4">
          <div class="flex items-start gap-4">
            <USkeleton class="w-14 h-14 rounded-2xl" />
            <div class="flex-1 space-y-2">
              <USkeleton class="h-6 w-48 rounded" />
              <USkeleton class="h-4 w-32 rounded" />
              <USkeleton class="h-5 w-64 rounded" />
            </div>
          </div>
          <USkeleton class="h-4 w-full rounded" />
          <USkeleton class="h-4 w-3/4 rounded" />
        </div>
        <div class="grid grid-cols-1 lg:grid-cols-3 gap-6">
          <USkeleton class="h-64 rounded-2xl" />
          <USkeleton class="h-64 rounded-2xl lg:col-span-2" />
        </div>
      </div>

      <div
        v-else-if="agent"
        class="space-y-6"
      >
        <MarketplaceDetailHeader :agent="agent" />

        <!-- Tabs -->
        <UTabs
          :items="tabs"
          :model-value="activeTab"
          @update:model-value="activeTab = $event as string"
        />

        <MarketplaceReviewsTab
          v-if="activeTab === 'reviews'"
          :agent-id="agentId"
          :creator-id="agent.creator_id"
        />

        <MarketplaceDetailsTab
          v-if="activeTab === 'details'"
          :agent="agent"
        />
      </div>

      <!-- Not found -->
      <div
        v-else
        class="flex flex-col items-center justify-center py-20"
      >
        <div class="flex items-center justify-center w-16 h-16 rounded-2xl bg-gray-100 dark:bg-gray-800 mb-4">
          <UIcon
            name="i-lucide-search-x"
            class="w-8 h-8 text-muted"
          />
        </div>
        <h3 class="text-base font-semibold mb-1">
          Agent not found
        </h3>
        <p class="text-sm text-muted mb-4">
          This agent may have been removed or made private.
        </p>
        <UButton
          variant="soft"
          color="neutral"
          size="sm"
          to="/marketplace"
        >
          Back to Marketplace
        </UButton>
      </div>
    </template>
  </UDashboardPanel>
</template>
