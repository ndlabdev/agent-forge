<script setup lang="ts">
import type { CustomToolOut } from '~/types/custom-tool'
import { useCustomToolsQuery, useDeleteCustomToolMutation } from '~/queries/useCustomTools'
import { useUserQuery } from '~/queries/useUser'

definePageMeta({ middleware: 'auth', keepalive: true })

const toast = useToast()

const { data: userData } = useUserQuery()
const userTier = computed(() => userData.value?.data?.tier ?? 'free')
const tierBlocked = computed(() => userTier.value === 'free')

const filters = ref<{ search?: string, method?: string }>({})
const { data: toolsData, isLoading } = useCustomToolsQuery(filters)

const tools = computed(() => toolsData.value?.data ?? [])
const deleteTarget = ref<CustomToolOut | null>(null)
const deleteTool = useDeleteCustomToolMutation()

async function confirmDelete() {
  if (!deleteTarget.value) return
  try {
    await deleteTool.mutateAsync(deleteTarget.value.id)
    toast.add({ title: 'Custom tool deleted', color: 'success' })
  } catch (err: unknown) {
    const msg = getErrorMessage(err, 'Failed to delete custom tool.')
    toast.add({ title: 'Error', description: msg, color: 'error' })
  } finally {
    deleteTarget.value = null
  }
}

const hasFilters = computed(() => !!(filters.value.search || filters.value.method))

function clearFilters() {
  filters.value = {}
}

const httpMethods = [
  { label: 'All Methods', value: '' },
  { label: 'GET', value: 'GET' },
  { label: 'POST', value: 'POST' },
  { label: 'PUT', value: 'PUT' },
  { label: 'PATCH', value: 'PATCH' },
  { label: 'DELETE', value: 'DELETE' }
]
</script>

<template>
  <UDashboardPanel id="custom-tools">
    <template #header>
      <UDashboardNavbar title="Custom Tools">
        <template #leading>
          <UDashboardSidebarCollapse />
        </template>
        <template #right>
          <UButton
            to="/custom-tools/new"
            icon="i-lucide-plus"
          >
            New Tool
          </UButton>
        </template>
      </UDashboardNavbar>
    </template>

    <template #body>
      <div v-if="tierBlocked" class="flex flex-col items-center justify-center gap-3 rounded-xl border border-default bg-muted/20 p-8 text-center">
        <UIcon name="i-lucide-lock" class="size-8 text-muted" />
        <div>
          <p class="text-sm font-semibold">Upgrade to Pro</p>
          <p class="text-xs text-muted mt-1">Create custom HTTP-based tools for your agents.</p>
        </div>
        <UButton to="/settings/billing" size="sm" color="primary">View Plans</UButton>
      </div>
      <div v-else class="space-y-5">
        <!-- Loading -->
        <div
          v-if="isLoading"
          class="space-y-4"
        >
          <div class="flex gap-3">
            <USkeleton
              v-for="i in 2"
              :key="i"
              class="h-9 w-36 rounded-lg"
            />
          </div>
          <div class="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 gap-4">
            <USkeleton
              v-for="i in 3"
              :key="i"
              class="h-32 rounded-lg"
            />
          </div>
        </div>

        <!-- Empty -->
        <UEmpty
          v-else-if="tools.length === 0 && !hasFilters"
          icon="i-lucide-wrench"
          title="No custom tools yet"
          description="Create HTTP-based tools for your agents to call external APIs."
          :actions="[
            { label: 'Create Tool', to: '/custom-tools/new', icon: 'i-lucide-plus' }
          ]"
        />

        <!-- Content -->
        <template v-else>
          <!-- Filters -->
          <div class="flex items-center gap-3">
            <UInput
              :model-value="filters.search ?? ''"
              placeholder="Search tools..."
              icon="i-lucide-search"
              class="w-64"
              @update:model-value="filters = { ...filters, search: $event || undefined }"
            />
            <USelect
              :model-value="filters.method ?? ''"
              :items="httpMethods"
              value-key="value"
              label-key="label"
              placeholder="Method"
              class="w-36"
              @update:model-value="filters = { ...filters, method: $event || undefined }"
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
            <span class="text-xs text-muted ml-auto">{{ tools.length }} tool{{ tools.length !== 1 ? 's' : '' }}</span>
          </div>

          <div
            v-if="tools.length > 0"
            class="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 gap-4"
          >
            <CustomToolCard
              v-for="tool in tools"
              :key="tool.id"
              :tool="tool"
              @delete="deleteTarget = tools.find(t => t.id === $event) ?? null"
            />
          </div>

          <!-- No results -->
          <div
            v-if="tools.length === 0 && !isLoading"
            class="text-center py-12"
          >
            <UIcon
              name="i-lucide-search-x"
              class="w-10 h-10 text-muted mx-auto mb-3"
            />
            <p class="text-sm font-medium">
              No tools found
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
        </template>

        <CommonConfirmModal
          :open="!!deleteTarget"
          title="Delete Custom Tool"
          :description="`Are you sure you want to delete ${deleteTarget?.display_name}? Agents using this tool will no longer be able to call it.`"
          confirm-label="Delete"
          :loading="deleteTool.isPending.value"
          @close="deleteTarget = null"
          @confirm="confirmDelete"
        />
      </div>
    </template>
  </UDashboardPanel>
</template>
