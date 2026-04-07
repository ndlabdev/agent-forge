<script setup lang="ts">
import { useAdminWorkflowDetailQuery } from '~/queries/useAdmin'

const props = defineProps<{
  open: boolean
  workflowId: string | null
}>()

defineEmits<{
  close: []
}>()

const { data, isLoading } = useAdminWorkflowDetailQuery(
  computed(() => props.workflowId ?? '')
)
const workflow = computed(() => data.value?.data)

const infoItems = computed(() => {
  if (!workflow.value) return []
  return [
    { label: 'Owner', value: workflow.value.owner_email },
    { label: 'Status', value: workflow.value.is_active ? 'Active' : 'Inactive' },
    { label: 'Steps', value: String(workflow.value.step_count) },
    { label: 'Total Runs', value: formatNumber(workflow.value.total_runs) },
    { label: 'Created', value: formatDateTimeFull(workflow.value.created_at) },
    { label: 'Updated', value: workflow.value.updated_at ? formatDateTimeFull(workflow.value.updated_at) : '-' }
  ]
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
          {{ workflow?.name || 'Workflow Details' }}
        </h3>
        <UBadge
          v-if="workflow"
          :color="workflow.is_active ? 'success' : 'neutral'"
          variant="subtle"
          size="xs"
        >
          {{ workflow.is_active ? 'Active' : 'Inactive' }}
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
        v-else-if="workflow"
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
        <div v-if="workflow.description">
          <p class="text-xs text-muted mb-1">
            Description
          </p>
          <div class="rounded-lg bg-muted/30 p-3 text-sm whitespace-pre-wrap break-words max-h-32 overflow-y-auto">
            {{ workflow.description }}
          </div>
        </div>

        <!-- Steps -->
        <div v-if="workflow.steps?.length">
          <p class="text-xs text-muted mb-1">
            Steps ({{ workflow.steps.length }})
          </p>
          <div class="space-y-2 max-h-64 overflow-y-auto">
            <div
              v-for="step in workflow.steps"
              :key="step.step_number"
              class="rounded-lg bg-muted/30 p-3 text-sm"
            >
              <div class="flex items-center gap-2">
                <UBadge
                  color="neutral"
                  variant="subtle"
                  size="xs"
                >
                  {{ step.step_number }}
                </UBadge>
                <UBadge
                  :color="step.condition ? 'warning' : 'info'"
                  variant="subtle"
                  size="xs"
                >
                  {{ step.condition ? 'condition' : 'agent' }}
                </UBadge>
                <UBadge
                  v-if="step.on_error === 'skip'"
                  color="neutral"
                  variant="subtle"
                  size="xs"
                >
                  skip on error
                </UBadge>
              </div>

              <!-- Agent step -->
              <template v-if="step.agent_id">
                <p class="text-xs text-muted mt-2">
                  Agent: <span class="font-medium text-default">{{ step.agent_name || step.agent_id }}</span>
                </p>
                <p
                  v-if="step.task_template"
                  class="text-xs text-muted mt-1 line-clamp-2"
                >
                  Task: {{ step.task_template }}
                </p>
              </template>

              <!-- Condition step -->
              <template v-if="step.condition">
                <p class="text-xs text-muted mt-2">
                  If <span>{{ step.condition.source }}</span>
                  <span class="font-medium"> {{ step.condition.operator }} </span>
                  <span v-if="step.condition.value">"{{ step.condition.value }}"</span>
                </p>
                <p class="text-xs text-muted">
                  Then: step {{ step.condition.then_step }} / Else: step {{ step.condition.else_step }}
                </p>
              </template>
            </div>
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
