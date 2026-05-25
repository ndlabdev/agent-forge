<script setup lang="ts">
import { usePromptMarketplaceQuery, useClonePromptMutation } from '~/queries/usePromptMarketplace'
import type { MarketplacePrompt } from '~/types/prompt'
import { getErrorMessage } from '~/utils/error'

definePageMeta({ middleware: 'auth' })

const toast = useToast()
const router = useRouter()

const searchInput = ref('')
const categoryInput = ref('')
const tagInput = ref('')

const searchDebounce = refDebounced(searchInput, 500)
const filters = computed(() => ({
  search: searchDebounce.value || undefined,
  category: categoryInput.value || undefined,
  tag: tagInput.value || undefined
}))

const hasFilters = computed(() =>
  !!(filters.value.search || filters.value.category || filters.value.tag)
)

function clearFilters() {
  searchInput.value = ''
  categoryInput.value = ''
  tagInput.value = ''
}

const { data, isLoading, fetchNextPage, hasNextPage, isFetchingNextPage } = usePromptMarketplaceQuery(filters)
const cloneMutation = useClonePromptMutation()
const cloningId = ref<string | null>(null)

const prompts = computed<MarketplacePrompt[]>(() =>
  (data.value?.pages ?? []).flatMap(p => p.data)
)
const total = computed(() => data.value?.pages?.[0]?.meta?.total ?? null)

async function doClone(p: MarketplacePrompt) {
  cloningId.value = p.id
  try {
    const res = await cloneMutation.mutateAsync(p.id)
    toast.add({ title: `Cloned “${res.data.name}”`, color: 'success' })
    router.push(`/prompt-library/${res.data.id}`)
  } catch (err) {
    toast.add({ title: 'Clone failed', description: getErrorMessage(err, ''), color: 'error' })
  } finally {
    cloningId.value = null
  }
}
</script>

<template>
  <UDashboardPanel id="prompt-marketplace">
    <template #header>
      <UDashboardNavbar title="Prompt Marketplace">
        <template #leading>
          <UDashboardSidebarCollapse />
        </template>
        <template #right>
          <UButton
            to="/prompt-library"
            icon="i-lucide-library"
            color="neutral"
            variant="outline"
            size="sm"
          >
            My Library
          </UButton>
        </template>
      </UDashboardNavbar>
    </template>

    <template #body>
      <div class="space-y-5">
        <!-- Filters -->
        <div class="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-[1fr_auto_auto_auto_auto] gap-3 items-center">
          <UInput
            v-model="searchInput"
            placeholder="Search prompts..."
            icon="i-lucide-search"
            class="w-full"
          />
          <UInput
            v-model="categoryInput"
            placeholder="Category"
            icon="i-lucide-tag"
            class="w-full"
          />
          <UInput
            v-model="tagInput"
            placeholder="Filter by tag"
            icon="i-lucide-hash"
            class="w-full"
          />
          <UButton
            v-if="hasFilters"
            variant="ghost"
            color="neutral"
            size="sm"
            icon="i-lucide-x"
            class="w-fit"
            @click="clearFilters"
          >
            Clear
          </UButton>
          <span class="text-sm text-muted sm:ml-auto">
            {{ total ?? 0 }} public prompt{{ (total ?? 0) !== 1 ? 's' : '' }}
          </span>
        </div>

        <!-- Loading -->
        <div
          v-if="isLoading"
          class="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 2xl:grid-cols-4 gap-4"
        >
          <USkeleton
            v-for="i in 6"
            :key="i"
            class="h-44 rounded-xl"
          />
        </div>

        <!-- Empty -->
        <UEmpty
          v-else-if="!prompts.length && !hasFilters"
          icon="i-lucide-store"
          title="No public prompts yet"
          description="Be the first to publish a prompt template to the marketplace from your library."
          :actions="[
            { label: 'Browse My Library', to: '/prompt-library', icon: 'i-lucide-library', variant: 'outline' as const, color: 'neutral' as const }
          ]"
        />

        <div
          v-else-if="!prompts.length && hasFilters"
          class="text-center py-12"
        >
          <UIcon name="i-lucide-search-x" class="w-10 h-10 text-muted mx-auto mb-3" />
          <p class="text-sm font-medium">
            No prompts match these filters
          </p>
          <UButton
            variant="outline"
            color="neutral"
            size="sm"
            class="mt-4"
            @click="clearFilters"
          >
            Clear all filters
          </UButton>
        </div>

        <!-- Grid -->
        <div
          v-else
          class="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 2xl:grid-cols-4 gap-4"
        >
          <div
            v-for="p in prompts"
            :key="p.id"
            class="group relative flex flex-col rounded-xl border border-gray-200 dark:border-gray-800 bg-white dark:bg-gray-900 transition-all hover:shadow-md hover:border-gray-300 dark:hover:border-gray-700 overflow-hidden"
          >
            <!-- Header -->
            <div class="flex items-start gap-3 p-4 pb-3">
              <div class="flex items-center justify-center w-9 h-9 rounded-lg bg-violet-50 dark:bg-violet-950 shrink-0">
                <UIcon
                  :name="p.icon"
                  class="w-4.5 h-4.5 text-violet-600 dark:text-violet-400"
                />
              </div>
              <div class="flex-1 min-w-0">
                <p class="text-sm font-semibold truncate">
                  {{ p.name }}
                </p>
                <p class="text-xs text-muted mt-0.5 truncate">
                  by {{ p.creator_name }}
                </p>
              </div>
              <UTooltip arrow text="Clone to my library">
                <UButton
                  icon="i-lucide-copy-plus"
                  size="xs"
                  color="primary"
                  variant="soft"
                  :loading="cloningId === p.id"
                  :disabled="cloneMutation.isPending.value && cloningId !== p.id"
                  aria-label="Clone prompt"
                  class="opacity-0 group-hover:opacity-100 transition-opacity"
                  @click="doClone(p)"
                />
              </UTooltip>
            </div>

            <!-- Description -->
            <p
              v-if="p.description"
              class="text-xs leading-4 text-muted px-4 pb-3 line-clamp-2"
            >
              {{ p.description }}
            </p>

            <!-- Tags -->
            <div
              v-if="p.tags.length > 0"
              class="flex items-center gap-1.5 px-4 pb-3 flex-wrap"
            >
              <span
                v-for="tag in p.tags.slice(0, 3)"
                :key="tag"
                class="inline-flex items-center gap-1 px-1.5 py-0.5 rounded-md bg-gray-100 dark:bg-gray-800 text-[11px] text-muted font-medium"
              >
                <UIcon name="i-lucide-hash" class="w-2.5 h-2.5" />
                {{ tag }}
              </span>
              <span
                v-if="p.tags.length > 3"
                class="text-[11px] text-muted"
              >
                +{{ p.tags.length - 3 }}
              </span>
            </div>

            <div class="flex-1" />

            <!-- Footer stats -->
            <div class="flex items-center gap-4 px-4 py-2.5 border-t border-gray-100 dark:border-gray-800 text-xs text-muted">
              <UTooltip arrow text="Clones">
                <span class="flex items-center gap-1">
                  <UIcon name="i-lucide-copy" class="w-3.5 h-3.5" />
                  {{ p.clone_count.toLocaleString() }}
                </span>
              </UTooltip>
              <UTooltip arrow text="Runs">
                <span class="flex items-center gap-1">
                  <UIcon name="i-lucide-play" class="w-3.5 h-3.5" />
                  {{ p.use_count.toLocaleString() }}
                </span>
              </UTooltip>
              <span class="ml-auto">
                {{ formatTimeAgo(p.published_at || p.created_at) }}
              </span>
            </div>
          </div>
        </div>

        <!-- Load more -->
        <div
          v-if="hasNextPage"
          class="flex justify-center pt-2"
        >
          <UButton
            variant="outline"
            color="neutral"
            icon="i-lucide-chevrons-down"
            :loading="isFetchingNextPage"
            @click="fetchNextPage()"
          >
            Load more
          </UButton>
        </div>
      </div>
    </template>
  </UDashboardPanel>
</template>
