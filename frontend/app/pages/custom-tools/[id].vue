<script setup lang="ts">
import type { CustomToolUpdate } from '~/types/custom-tool'
import { useCustomToolQuery, useUpdateCustomToolMutation } from '~/queries/useCustomTools'

definePageMeta({ middleware: 'auth' })

const route = useRoute()
const id = computed(() => route.params.id as string)

const toast = useToast()
const { data: toolData, isLoading } = useCustomToolQuery(id)
const updateTool = useUpdateCustomToolMutation(id)

const tool = computed(() => toolData.value?.data ?? null)

const activeTab = ref('configuration')
const tabs = [
  { label: 'Configuration', value: 'configuration', icon: 'i-lucide-settings' },
  { label: 'Test', value: 'test', icon: 'i-lucide-play' }
]

async function onUpdate(data: CustomToolUpdate) {
  try {
    await updateTool.mutateAsync(data as CustomToolUpdate)
    toast.add({ title: 'Custom tool updated', color: 'success' })
  } catch (err: unknown) {
    const msg = getErrorMessage(err, 'Failed to update custom tool.')
    toast.add({ title: 'Error', description: msg, color: 'error' })
  }
}
</script>

<template>
  <UDashboardPanel id="custom-tool-detail">
    <template #header>
      <UDashboardNavbar :title="tool?.display_name ?? 'Custom Tool'">
        <template #leading>
          <UDashboardSidebarCollapse />
        </template>
        <template #right>
          <div class="flex items-center gap-2">
            <UBadge
              v-if="tool?.http_method"
              size="sm"
              variant="subtle"
            >
              {{ tool.http_method }}
            </UBadge>
            <UBadge
              v-if="tool?.org_id"
              size="sm"
              color="warning"
              variant="subtle"
            >
              Organization
            </UBadge>
          </div>
        </template>
      </UDashboardNavbar>
    </template>

    <template #body>
      <!-- Loading -->
      <div
        v-if="isLoading"
        class="space-y-4"
      >
        <USkeleton class="h-10 w-64 rounded-lg" />
        <USkeleton class="h-96 rounded-lg" />
      </div>

      <template v-else-if="tool">
        <!-- Tabs -->
        <div class="flex gap-2 mb-6">
          <UButton
            v-for="tab in tabs"
            :key="tab.value"
            :icon="tab.icon"
            :variant="activeTab === tab.value ? 'solid' : 'ghost'"
            :color="activeTab === tab.value ? 'primary' : 'neutral'"
            size="sm"
            @click="activeTab = tab.value"
          >
            {{ tab.label }}
          </UButton>
        </div>

        <!-- Configuration tab -->
        <div
          v-show="activeTab === 'configuration'"
          class="max-w-2xl space-y-4"
        >
          <UAlert
            v-if="!tool.can_manage"
            icon="i-lucide-lock"
            color="neutral"
            variant="subtle"
            title="View only"
            description="This is the organization's tool: its agents use it, and only its owner or an admin can change it."
            data-testid="tool-view-only"
          />
          <fieldset
            :disabled="!tool.can_manage"
            class="contents"
          >
            <CustomToolForm
              :initial="tool"
              :loading="updateTool.isPending.value"
              is-edit
              @submit="onUpdate"
            />
          </fieldset>
        </div>

        <!-- Test tab -->
        <div
          v-show="activeTab === 'test'"
          class="max-w-2xl"
        >
          <CustomToolTestPanel :tool="tool" />
        </div>
      </template>
    </template>
  </UDashboardPanel>
</template>
