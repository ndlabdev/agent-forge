<script setup lang="ts">
import type { GalleryCategory, GalleryFilters, GallerySort, ListingKind } from '~/types/gallery'
import { useGalleryQuery } from '~/queries/useGallery'

definePageMeta({ middleware: 'auth', keepalive: true })
useSeoMeta({ title: 'Gallery' })

const route = useRoute()
const router = useRouter()

// The filters live in the URL, so a filtered view can be shared or reloaded.
const search = ref(typeof route.query.q === 'string' ? route.query.q : '')
const debouncedSearch = refDebounced(search, 300)
const kind = ref<ListingKind | 'all'>((route.query.kind as ListingKind) || 'all')
const category = ref<GalleryCategory | null>((route.query.category as GalleryCategory) || null)
const sort = ref<GallerySort>((route.query.sort as GallerySort) || 'popular')
const source = ref<'all' | 'official' | 'community'>((route.query.source as 'official' | 'community') || 'all')

const filters = computed<GalleryFilters>(() => ({
  q: debouncedSearch.value.trim() || undefined,
  kind: kind.value === 'all' ? undefined : kind.value,
  category: category.value ?? undefined,
  source: source.value === 'all' ? undefined : source.value,
  sort: sort.value === 'popular' ? undefined : sort.value
}))

watch(filters, (f) => {
  router.replace({ query: Object.fromEntries(Object.entries(f).filter(([, v]) => v)) })
})

const { data, isLoading, isError, refetch } = useGalleryQuery(filters)
const listings = computed(() => data.value?.data ?? [])
const counts = computed(() => data.value?.meta.categories ?? {})
const totalFound = computed(() => Object.values(counts.value).reduce((a, b) => a + b, 0))

const kindTabs = [
  { label: 'All', value: 'all' },
  { label: 'Agents', value: 'agent' },
  { label: 'Multi-step', value: 'multi_step' },
  { label: 'Prompts', value: 'prompt' }
]
const sortOptions = [
  { label: 'Popular', value: 'popular' },
  { label: 'Top rated', value: 'rating' },
  { label: 'Newest', value: 'new' },
  { label: 'A–Z', value: 'name' }
]

const hasFilters = computed(() => !!(filters.value.q || filters.value.kind || filters.value.category || filters.value.source))
function clearFilters() {
  search.value = ''
  kind.value = 'all'
  category.value = null
  source.value = 'all'
}
</script>

<template>
  <UDashboardPanel id="gallery">
    <template #header>
      <UDashboardNavbar title="Gallery">
        <template #leading>
          <UDashboardSidebarCollapse />
        </template>
        <template #right>
          <UButton
            to="/gallery/mine"
            icon="i-lucide-upload"
            color="neutral"
            variant="outline"
            size="sm"
            label="Your listings"
          />
        </template>
      </UDashboardNavbar>
    </template>

    <template #body>
      <div class="primary-aa mx-auto w-full max-w-6xl space-y-6">
        <div class="space-y-1">
          <h2 class="text-xl font-semibold text-highlighted">
            Start from something that works
          </h2>
          <p class="max-w-2xl text-sm text-toned">
            Official agents and prompts written by Heedpilot, and ones the community shares after a check. Installing one
            makes your own copy — it asks you before anything that acts outside, and you can change everything.
          </p>
        </div>

        <div class="flex flex-col gap-3 sm:flex-row sm:items-center">
          <UInput
            v-model="search"
            icon="i-lucide-search"
            placeholder="Search agents and prompts"
            aria-label="Search the Gallery"
            class="w-full sm:max-w-sm"
          />
          <UTabs
            v-model="kind"
            :items="kindTabs"
            :content="false"
            size="sm"
            :ui="{ trigger: 'data-[state=inactive]:text-toned' }"
            class="w-full sm:w-auto"
          />
          <USelect
            v-model="source"
            :items="[{ label: 'Everyone', value: 'all' }, { label: 'Official', value: 'official' }, { label: 'Community', value: 'community' }]"
            aria-label="Published by"
            class="w-full sm:w-36"
          />
          <USelect
            v-model="sort"
            :items="sortOptions"
            aria-label="Sort"
            class="w-full sm:ml-auto sm:w-36"
          />
        </div>

        <div
          class="flex flex-wrap gap-2"
          role="group"
          aria-label="Categories"
        >
          <UButton
            :variant="category === null ? 'solid' : 'outline'"
            color="neutral"
            size="sm"
            :aria-pressed="category === null"
            @click="category = null"
          >
            All
            <span class="text-xs opacity-80">{{ totalFound }}</span>
          </UButton>
          <UButton
            v-for="c in GALLERY_CATEGORIES"
            :key="c.value"
            :variant="category === c.value ? 'solid' : 'outline'"
            color="neutral"
            size="sm"
            :icon="c.icon"
            :aria-pressed="category === c.value"
            :disabled="!counts[c.value] && category !== c.value"
            @click="category = category === c.value ? null : c.value"
          >
            {{ c.label }}
            <span class="text-xs opacity-80">{{ counts[c.value] ?? 0 }}</span>
          </UButton>
        </div>

        <div
          v-if="isLoading"
          class="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-3"
        >
          <USkeleton
            v-for="i in 6"
            :key="i"
            class="h-52 rounded-2xl"
          />
        </div>

        <UAlert
          v-else-if="isError"
          color="error"
          variant="subtle"
          icon="i-lucide-circle-alert"
          title="The Gallery didn't load"
          :actions="[{ label: 'Try again', onClick: () => { refetch() } }]"
        />

        <div
          v-else-if="listings.length"
          class="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-3"
        >
          <GalleryCard
            v-for="listing in listings"
            :key="listing.slug"
            :listing="listing"
          />
        </div>

        <div
          v-else
          class="flex flex-col items-center py-16 text-center"
        >
          <UIcon
            name="i-lucide-search-x"
            class="mb-3 size-8 text-toned"
          />
          <p class="text-sm font-medium text-highlighted">
            Nothing matches
          </p>
          <p class="mt-1 text-sm text-toned">
            Try other words, or another category.
          </p>
          <UButton
            v-if="hasFilters"
            class="mt-4"
            variant="soft"
            color="neutral"
            icon="i-lucide-x"
            @click="clearFilters"
          >
            Clear filters
          </UButton>
        </div>
      </div>
    </template>
  </UDashboardPanel>
</template>
