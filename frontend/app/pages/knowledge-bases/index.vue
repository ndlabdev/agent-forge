<script setup lang="ts">
import type { KBOut } from '~/types/knowledge-base'
import { useKnowledgeBasesQuery } from '~/queries/useKnowledgeBases'

definePageMeta({ middleware: 'auth', keepalive: true })

const filters = ref<{ search?: string }>({})
const { data: kbsData, isLoading } = useKnowledgeBasesQuery(filters)

const kbs = computed(() => kbsData.value?.data ?? [])
const deleteTarget = ref<KBOut | null>(null)

const hasFilters = computed(() => !!filters.value.search)

function clearFilters() {
  filters.value = {}
}
</script>

<template>
  <UDashboardPanel id="knowledge-bases">
    <template #header>
      <UDashboardNavbar title="Knowledge Bases">
        <template #leading>
          <UDashboardSidebarCollapse />
        </template>
        <template #right>
          <UButton
            to="/knowledge-bases/new"
            icon="i-lucide-plus"
          >
            New KB
          </UButton>
        </template>
      </UDashboardNavbar>
    </template>

    <template #body>
      <div class="space-y-5">
        <!-- Loading -->
        <div v-if="isLoading" class="space-y-4">
          <USkeleton class="h-9 w-64 rounded-lg" />
          <div class="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 gap-4">
            <USkeleton v-for="i in 3" :key="i" class="h-36 rounded-lg" />
          </div>
        </div>

        <!-- Empty -->
        <UEmpty
          v-else-if="kbs.length === 0 && !hasFilters"
          icon="i-lucide-database"
          title="No knowledge bases yet"
          description="Upload documents to create a knowledge base for your agents to reference."
          :actions="[
            { label: 'Create Knowledge Base', to: '/knowledge-bases/new', icon: 'i-lucide-plus' }
          ]"
        />

        <!-- Content -->
        <template v-else>
          <div class="flex items-center gap-3">
            <UInput
              :model-value="filters.search ?? ''"
              placeholder="Search knowledge bases..."
              icon="i-lucide-search"
              class="w-64"
              @update:model-value="filters = { ...filters, search: $event || undefined }"
            />
            <UBadge
              v-if="hasFilters"
              color="neutral"
              variant="subtle"
              class="cursor-pointer"
              @click="clearFilters"
            >
              Clear filters
            </UBadge>
            <span class="text-xs text-muted ml-auto">
              {{ kbs.length }} KB{{ kbs.length !== 1 ? 's' : '' }}
            </span>
          </div>

          <div
            v-if="kbs.length > 0"
            class="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 gap-4"
          >
            <KbCard
              v-for="kb in kbs"
              :key="kb.id"
              :kb="kb"
              @delete="deleteTarget = kbs.find(k => k.id === $event) ?? null"
            />
          </div>

          <!-- No results -->
          <div v-if="kbs.length === 0 && !isLoading" class="text-center py-12">
            <UIcon name="i-lucide-search-x" class="w-10 h-10 text-muted mx-auto mb-3" />
            <p class="text-sm font-medium">No knowledge bases found</p>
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
        </template>
      </div>

      <KbDeleteModal
        :kb="deleteTarget"
        @close="deleteTarget = null"
      />
    </template>
  </UDashboardPanel>
</template>
