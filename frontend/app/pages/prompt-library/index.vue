<script setup lang="ts">
import { usePromptsQuery, type PromptListFilters } from '~/queries/usePromptTemplates'
import type { PromptTemplate } from '~/types/prompt'
import { getErrorMessage } from '~/utils/error'
import { PROMPT_CATEGORIES } from '~/utils/promptLibrary'

definePageMeta({ middleware: 'auth' })

// docs/PROMPT_LIBRARY_PLAN.md §8.2
const filters = ref<PromptListFilters>({ scope: 'all', sort: 'updated' })
const search = ref('')
const searched = refDebounced(search, 400)
watch(searched, v => filters.value = { ...filters.value, search: v.trim() || undefined })

const { data, isLoading, isError, error, refetch } = usePromptsQuery(filters)
const { org } = useOrgRole()

const templates = computed<PromptTemplate[]>(() => data.value?.data ?? [])
const filtered = computed(() => !!(filters.value.search || filters.value.category || filters.value.scope !== 'all'))

const scopeItems = computed(() => [
  { label: 'All', value: 'all' },
  { label: 'Mine', value: 'mine' },
  { label: org.value?.name ?? 'Organization', value: 'org' }
])
const categoryItems = [{ label: 'All categories', value: 'all' }, ...PROMPT_CATEGORIES.map(c => ({ label: c.label, value: c.value, icon: c.icon }))]
const sortItems = [
  { label: 'Recently updated', value: 'updated' },
  { label: 'Most used', value: 'used' },
  { label: 'Name', value: 'name' }
]

function clearFilters() {
  search.value = ''
  filters.value = { scope: 'all', sort: filters.value.sort }
}

// The one-line explanation, until it is dismissed (this browser only).
const introHidden = ref(false)
onMounted(() => {
  try {
    introHidden.value = localStorage.getItem('prompt-library-intro') === 'hidden'
  } catch { /* storage blocked: show it */ }
})
function hideIntro() {
  introHidden.value = true
  try {
    localStorage.setItem('prompt-library-intro', 'hidden')
  } catch { /* nothing to keep */ }
}
</script>

<template>
  <UDashboardPanel id="prompt-library">
    <template #header>
      <UDashboardNavbar title="Prompt Library">
        <template #leading>
          <UDashboardSidebarCollapse />
        </template>
        <template #right>
          <UButton
            to="/gallery?kind=prompt"
            icon="i-lucide-layout-grid"
            color="neutral"
            variant="outline"
            size="sm"
            label="Gallery"
          />
          <UButton
            to="/prompt-library/new"
            label="New prompt"
            icon="i-lucide-plus"
            size="sm"
            class="primary-aa"
          />
        </template>
      </UDashboardNavbar>
    </template>

    <template #body>
      <div class="primary-aa space-y-5">
        <div
          v-if="!introHidden"
          class="flex items-start gap-3 rounded-xl bg-elevated/50 px-4 py-3 text-sm"
        >
          <UIcon
            name="i-lucide-scroll-text"
            class="size-5 shrink-0 text-violet-700 dark:text-violet-300 mt-0.5"
          />
          <p class="flex-1">
            Instructions you write once and use in many agents. Changes are safe: edit a draft, release it when it's ready, and roll back in one click.
          </p>
          <UButton
            icon="i-lucide-x"
            color="neutral"
            variant="ghost"
            size="xs"
            aria-label="Hide this explanation"
            @click="hideIntro"
          />
        </div>

        <div class="flex flex-wrap items-center gap-2">
          <UInput
            v-model="search"
            icon="i-lucide-search"
            placeholder="Search prompts"
            aria-label="Search prompts"
            class="w-full sm:w-64"
          />
          <UTabs
            v-if="org"
            :model-value="filters.scope"
            :items="scopeItems"
            :content="false"
            size="sm"
            aria-label="Whose prompts"
            @update:model-value="(v: string | number) => filters = { ...filters, scope: v as PromptListFilters['scope'] }"
          />
          <USelect
            :model-value="filters.category ?? 'all'"
            :items="categoryItems"
            aria-label="Category"
            class="w-44"
            @update:model-value="(v: string) => filters = { ...filters, category: v === 'all' ? undefined : v }"
          />
          <USelect
            :model-value="filters.sort"
            :items="sortItems"
            aria-label="Sort by"
            class="w-44"
            @update:model-value="(v: string) => filters = { ...filters, sort: v as PromptListFilters['sort'] }"
          />
        </div>

        <div
          v-if="isLoading"
          class="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 gap-4"
          aria-busy="true"
        >
          <USkeleton
            v-for="i in 6"
            :key="i"
            class="h-44 rounded-2xl"
          />
        </div>

        <UAlert
          v-else-if="isError"
          color="error"
          variant="subtle"
          icon="i-lucide-circle-x"
          title="Couldn't load your prompts"
          :description="getErrorMessage(error, '')"
          :actions="[{ label: 'Try again', color: 'neutral', variant: 'outline', onClick: () => { refetch() } }]"
        />

        <UEmpty
          v-else-if="!templates.length && !filtered"
          icon="i-lucide-scroll-text"
          title="No prompts yet"
          description="Write instructions once and use them in several agents — or start from one of the Gallery's prompts."
          :actions="[
            { label: 'Write a prompt', icon: 'i-lucide-plus', to: '/prompt-library/new' },
            { label: 'Start from the Gallery', to: '/gallery?kind=prompt', icon: 'i-lucide-layout-grid', variant: 'outline' as const, color: 'neutral' as const }
          ]"
        />

        <div
          v-else-if="!templates.length"
          class="text-center py-12"
        >
          <UIcon
            name="i-lucide-search-x"
            class="size-10 text-toned mx-auto mb-3"
          />
          <p class="text-sm font-medium">
            Nothing matches
          </p>
          <UButton
            variant="outline"
            color="neutral"
            size="sm"
            class="mt-4"
            label="Clear filters"
            @click="clearFilters"
          />
        </div>

        <div
          v-else
          class="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 gap-4"
        >
          <PromptCard
            v-for="t in templates"
            :key="t.id"
            :template="t"
          />
        </div>
      </div>
    </template>
  </UDashboardPanel>
</template>
