<script setup lang="ts">
import { useMarketplaceAgentQuery, useCloneAgentMutation } from '~/queries/useMarketplace'
import { useMyReviewQuery } from '~/queries/useReviews'
import { useUserQuery } from '~/queries/useUser'

definePageMeta({ middleware: 'auth' })

const route = useRoute()
const agentId = computed(() => route.params.id as string)

const { data: agentData, isLoading } = useMarketplaceAgentQuery(agentId)
const agent = computed(() => agentData.value?.data)

const { data: myReviewData } = useMyReviewQuery(agentId)
const myReview = computed(() => myReviewData.value?.data ?? null)

const { modelLabels } = useAIModelMaps()
const { toolLabels: toolLabelMap } = useToolMaps()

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

// Check if current user owns this agent
const { data: userData } = useUserQuery()
const isOwnAgent = computed(() => userData.value?.data?.id === agent.value?.creator_id)

// Tabs
const activeTab = ref('reviews')
const tabs = [
  { label: 'Reviews', value: 'reviews', icon: 'i-lucide-message-square' },
  { label: 'Details', value: 'details', icon: 'i-lucide-info' }
]

const successPercent = computed(() => agent.value ? Math.round(agent.value.success_rate * 100) : 0)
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
          <USeparator orientation="vertical" class="h-5 mx-1" />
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
        <!-- Agent header card -->
        <div class="rounded-2xl border border-gray-200 dark:border-gray-800 bg-white dark:bg-gray-900 overflow-hidden">
          <!-- Top gradient bar -->
          <div class="h-1.5 bg-linear-to-r from-primary-400 via-primary-500 to-primary-600" />

          <div class="p-6 space-y-5">
            <div class="flex flex-col sm:flex-row items-start gap-4">
              <div class="flex items-center justify-center w-14 h-14 rounded-2xl bg-linear-to-br from-primary-50 to-primary-100 dark:from-primary-950 dark:to-primary-900 shrink-0 ring-1 ring-primary-200/50 dark:ring-primary-800/50">
                <UIcon
                  name="i-lucide-bot"
                  class="w-7 h-7 text-primary-500"
                />
              </div>

              <div class="flex-1 min-w-0">
                <h1 class="text-xl font-bold">
                  {{ agent.name }}
                </h1>
                <p class="text-sm text-muted mt-0.5">
                  by {{ agent.creator_name }}
                </p>

                <div class="flex flex-wrap items-center gap-3 mt-3">
                  <UBadge
                    :color="getModelColor(agent.model_preference)"
                    variant="subtle"
                  >
                    {{ modelLabels[agent.model_preference] ?? agent.model_preference }}
                  </UBadge>

                  <div v-if="agent.review_count > 0" class="flex items-center gap-1.5">
                    <MarketplaceStarRating
                      :model-value="agent.avg_rating"
                      readonly
                      size="sm"
                    />
                    <span class="text-sm font-medium">
                      {{ agent.avg_rating.toFixed(1) }}
                    </span>
                    <span class="text-xs text-muted">
                      ({{ agent.review_count }} {{ agent.review_count === 1 ? 'review' : 'reviews' }})
                    </span>
                  </div>
                  <span v-else class="text-xs text-muted">No reviews yet</span>
                </div>
              </div>
            </div>

            <p
              v-if="agent.description"
              class="text-sm text-muted leading-relaxed"
            >
              {{ agent.description }}
            </p>

            <!-- Stats grid -->
            <div class="grid grid-cols-2 sm:grid-cols-4 gap-3">
              <div class="flex items-center gap-2.5 p-3 rounded-xl bg-gray-50 dark:bg-gray-800/50">
                <div class="flex items-center justify-center w-8 h-8 rounded-lg bg-blue-50 dark:bg-blue-950">
                  <UIcon name="i-lucide-copy" class="w-4 h-4 text-blue-500" />
                </div>
                <div>
                  <p class="text-sm font-semibold">{{ formatNumber(agent.clone_count) }}</p>
                  <p class="text-[11px] text-muted">Clones</p>
                </div>
              </div>
              <div class="flex items-center gap-2.5 p-3 rounded-xl bg-gray-50 dark:bg-gray-800/50">
                <div class="flex items-center justify-center w-8 h-8 rounded-lg bg-violet-50 dark:bg-violet-950">
                  <UIcon name="i-lucide-play" class="w-4 h-4 text-violet-500" />
                </div>
                <div>
                  <p class="text-sm font-semibold">{{ formatNumber(agent.total_runs) }}</p>
                  <p class="text-[11px] text-muted">Runs</p>
                </div>
              </div>
              <div class="flex items-center gap-2.5 p-3 rounded-xl bg-gray-50 dark:bg-gray-800/50">
                <div class="flex items-center justify-center w-8 h-8 rounded-lg bg-emerald-50 dark:bg-emerald-950">
                  <UIcon name="i-lucide-check-circle" class="w-4 h-4 text-emerald-500" />
                </div>
                <div>
                  <p class="text-sm font-semibold" :class="getSuccessRateColor(successPercent)">{{ successPercent }}%</p>
                  <p class="text-[11px] text-muted">Success</p>
                </div>
              </div>
              <div class="flex items-center gap-2.5 p-3 rounded-xl bg-gray-50 dark:bg-gray-800/50">
                <div class="flex items-center justify-center w-8 h-8 rounded-lg bg-amber-50 dark:bg-amber-950">
                  <UIcon name="i-lucide-star" class="w-4 h-4 text-amber-500" />
                </div>
                <div>
                  <p class="text-sm font-semibold">{{ agent.avg_rating.toFixed(1) }}</p>
                  <p class="text-[11px] text-muted">Rating</p>
                </div>
              </div>
            </div>

            <!-- Tools -->
            <div v-if="agent.tools.length > 0">
              <p class="text-xs font-medium text-muted mb-2">Tools</p>
              <div class="flex flex-wrap gap-2">
                <span
                  v-for="tool in agent.tools"
                  :key="tool"
                  class="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-lg bg-gray-50 dark:bg-gray-800/80 text-xs font-medium ring-1 ring-gray-200/60 dark:ring-gray-700/60"
                >
                  <UIcon name="i-lucide-wrench" class="w-3 h-3 text-muted" />
                  {{ toolLabelMap[tool] ?? tool }}
                </span>
              </div>
            </div>
          </div>
        </div>

        <!-- Tabs -->
        <UTabs
          :items="tabs"
          :model-value="activeTab"
          @update:model-value="activeTab = $event as string"
        />

        <!-- Reviews tab -->
        <div v-if="activeTab === 'reviews'" class="grid grid-cols-1 lg:grid-cols-3 gap-6">
          <!-- Summary + your review (sidebar) -->
          <div class="space-y-6 order-2 lg:order-1">
            <div class="rounded-2xl border border-gray-200 dark:border-gray-800 bg-white dark:bg-gray-900 p-5">
              <h3 class="text-sm font-semibold mb-4 flex items-center gap-2">
                <UIcon name="i-lucide-bar-chart-3" class="w-4 h-4 text-muted" />
                Rating Summary
              </h3>
              <MarketplaceReviewSummary :agent-id="agentId" />
            </div>

            <div class="rounded-2xl border border-gray-200 dark:border-gray-800 bg-white dark:bg-gray-900 p-5">
              <h3 class="text-sm font-semibold mb-4 flex items-center gap-2">
                <UIcon
                  :name="myReview ? 'i-lucide-pencil' : 'i-lucide-message-square-plus'"
                  class="w-4 h-4 text-muted"
                />
                {{ myReview ? 'Your Review' : 'Write a Review' }}
              </h3>
              <MarketplaceReviewForm
                :agent-id="agentId"
                :existing-review="myReview"
                :is-own-agent="isOwnAgent"
              />
            </div>
          </div>

          <!-- Review list -->
          <div class="lg:col-span-2 order-1 lg:order-2">
            <MarketplaceReviewList :agent-id="agentId" />
          </div>
        </div>

        <!-- Details tab -->
        <div
          v-if="activeTab === 'details'"
          class="rounded-2xl border border-gray-200 dark:border-gray-800 bg-white dark:bg-gray-900 p-6"
        >
          <div class="grid grid-cols-1 sm:grid-cols-2 gap-6">
            <div class="space-y-1">
              <p class="text-xs text-muted font-medium">Model</p>
              <div class="flex items-center gap-2">
                <UIcon name="i-lucide-cpu" class="w-4 h-4 text-muted" />
                <p class="text-sm font-medium">
                  {{ modelLabels[agent.model_preference] ?? agent.model_preference }}
                </p>
              </div>
            </div>
            <div class="space-y-1">
              <p class="text-xs text-muted font-medium">Created</p>
              <div class="flex items-center gap-2">
                <UIcon name="i-lucide-calendar" class="w-4 h-4 text-muted" />
                <p class="text-sm font-medium">{{ formatDateTime(agent.created_at) }}</p>
              </div>
            </div>
            <div class="space-y-1">
              <p class="text-xs text-muted font-medium">Last updated</p>
              <div class="flex items-center gap-2">
                <UIcon name="i-lucide-clock" class="w-4 h-4 text-muted" />
                <p class="text-sm font-medium">{{ formatDateTime(agent.updated_at) }}</p>
              </div>
            </div>
            <div class="space-y-1">
              <p class="text-xs text-muted font-medium">Tools</p>
              <div class="flex items-center gap-2">
                <UIcon name="i-lucide-wrench" class="w-4 h-4 text-muted" />
                <p class="text-sm font-medium">{{ agent.tools.length }} tools configured</p>
              </div>
            </div>
          </div>
        </div>
      </div>

      <!-- Not found -->
      <div
        v-else
        class="flex flex-col items-center justify-center py-20"
      >
        <div class="flex items-center justify-center w-16 h-16 rounded-2xl bg-gray-100 dark:bg-gray-800 mb-4">
          <UIcon name="i-lucide-search-x" class="w-8 h-8 text-muted" />
        </div>
        <h3 class="text-base font-semibold mb-1">Agent not found</h3>
        <p class="text-sm text-muted mb-4">This agent may have been removed or made private.</p>
        <UButton variant="soft" color="neutral" size="sm" to="/marketplace">
          Back to Marketplace
        </UButton>
      </div>
    </template>
  </UDashboardPanel>
</template>
