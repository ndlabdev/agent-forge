<script setup lang="ts">
import { useAdminAgentDetailQuery } from '~/queries/useAdmin'
import { MODEL_LABELS, AVAILABLE_TOOLS } from '~/utils/constants'

const props = defineProps<{
  open: boolean
  agentId: string | null
}>()

defineEmits<{
  close: []
}>()

const { data, isLoading } = useAdminAgentDetailQuery(
  computed(() => props.agentId ?? '')
)
const agent = computed(() => data.value?.data)

const TOOL_LABELS: Record<string, string> = Object.fromEntries(
  AVAILABLE_TOOLS.map(t => [t.value, t.label])
)

const infoItems = computed(() => {
  if (!agent.value) return []
  return [
    { label: 'Agent ID', value: agent.value.id },
    { label: 'Owner', value: agent.value.owner_email },
    { label: 'Model', value: MODEL_LABELS[agent.value.model_preference] || agent.value.model_preference },
    { label: 'Status', value: agent.value.is_active ? 'Active' : 'Disabled' },
    { label: 'Visibility', value: agent.value.is_public ? 'Public' : 'Private' },
    { label: 'Version', value: `v${agent.value.version}` },
    { label: 'Max Steps', value: String(agent.value.max_steps) },
    { label: 'Max Budget', value: formatCost(agent.value.max_budget) },
    { label: 'Total Runs', value: formatNumber(agent.value.total_runs) },
    { label: 'Success Rate', value: `${agent.value.success_rate}%` },
    { label: 'Clones', value: String(agent.value.clone_count) },
    { label: 'Created', value: formatDateTimeFull(agent.value.created_at) },
    { label: 'Updated', value: agent.value.updated_at ? formatDateTimeFull(agent.value.updated_at) : '—' }
  ]
})

const toolLabels = computed(() => {
  if (!agent.value?.tools?.length) return []
  return agent.value.tools.map(t => TOOL_LABELS[t] || t)
})
</script>

<template>
  <UModal
    :open="open"
    @close="$emit('close')"
  >
    <template #header>
      <div class="flex items-center gap-2">
        <h3 class="text-base font-semibold truncate">
          {{ agent?.name || 'Agent Details' }}
        </h3>
        <UBadge
          v-if="agent"
          :color="agent.is_active ? 'success' : 'error'"
          variant="subtle"
          size="xs"
        >
          {{ agent.is_active ? 'Active' : 'Disabled' }}
        </UBadge>
        <UBadge
          v-if="agent?.is_public"
          color="info"
          variant="subtle"
          size="xs"
        >
          Public
        </UBadge>
      </div>
    </template>

    <template #body>
      <div
        v-if="isLoading"
        class="space-y-3"
      >
        <USkeleton
          v-for="i in 6"
          :key="i"
          class="h-5 rounded"
        />
      </div>

      <div
        v-else-if="agent"
        class="space-y-4"
      >
        <!-- Info grid -->
        <div class="grid grid-cols-2 gap-x-4 gap-y-2">
          <div
            v-for="item in infoItems"
            :key="item.label"
          >
            <p class="text-xs text-muted">
              {{ item.label }}
            </p>
            <p class="text-sm font-medium truncate">
              {{ item.value }}
            </p>
          </div>
        </div>

        <!-- Description -->
        <div v-if="agent.description">
          <p class="text-xs text-muted mb-1">
            Description
          </p>
          <div class="rounded-lg bg-muted/30 p-3 text-sm whitespace-pre-wrap break-words max-h-32 overflow-y-auto">
            {{ agent.description }}
          </div>
        </div>

        <!-- System Prompt -->
        <div>
          <p class="text-xs text-muted mb-1">
            System Prompt
          </p>
          <div class="rounded-lg bg-muted/30 p-3 text-sm whitespace-pre-wrap break-words max-h-48 overflow-y-auto">
            {{ agent.system_prompt || 'No system prompt' }}
          </div>
        </div>

        <!-- Tools -->
        <div v-if="toolLabels.length > 0">
          <p class="text-xs text-muted mb-1">
            Tools ({{ toolLabels.length }})
          </p>
          <div class="flex flex-wrap gap-1.5">
            <UBadge
              v-for="tool in toolLabels"
              :key="tool"
              color="neutral"
              variant="subtle"
              size="xs"
            >
              {{ tool }}
            </UBadge>
          </div>
        </div>
      </div>
    </template>

    <template #footer>
      <div class="flex justify-end">
        <UButton
          color="neutral"
          variant="outline"
          @click="$emit('close')"
        >
          Close
        </UButton>
      </div>
    </template>
  </UModal>
</template>
